"""Real timer, placeholder, anchor and tick code, offline on both Lua engines."""
import unittest
import wrath_cleu_fixture as fixture
from test_wrath_auras import ROOT
from test_wrath_meter import METER


def prepare(engine, lab=None):
    lua=fixture.vm(engine)
    def part(path,start,end):
        return fixture.section((ROOT/'WeakAuras'/path).read_text('utf-8-sig'),start,end)
    sub="SubRegionTypes/SubText.lua"
    types="Types.lua"
    wa="WeakAuras.lua"
    lua.execute("""
    local L=WeakAuras.L
    local abs,ceil=math.abs,math.ceil
    local simpleFormatters={
    """+part(types,'  time = {','---@alias optionAdder')+
    part(types,'Private.wholeSecondProgressFormatters =','---@type table<string, FormatType>')+
    'local defs={'+part(types,'  timed = {','  Money = {')+'}\n'+
    part('Prototypes.lua','Private.dynamic_texts = {','  ["t"] = {')+'}\n'+
    part(wa,'local function ReplaceValuePlaceHolders(', 'function Private.ParseTextStr(')+
    part(sub,'local function phaseStart(', 'local function modify(')+
    part('RegionTypes/AuraBar.lua','local funcs = {\n  AnchorSubRegion = function','  SetIconColor = function')+'}\n'+
    part('RegionTypes/Icon.lua','local function AnchorSubRegion(', 'local function cooldown_onUpdate(')+
    """
    Private.aurabarAnchor=funcs.AnchorSubRegion
    Private.GetProgressSourceFor=function()if timePoint then return {1,'timer'}end end
    Private.point_types={CENTER=true,LEFT=true,RIGHT=true}
    local markers=0
    WeakAuras.ReplaceRaidMarkerSymbols=function(s)markers=markers+1;return s end
    Private.stockRaidMarkerSymbols=WeakAuras.ReplaceRaidMarkerSymbols
    function markerCalls()return markers end
    writes,anchors=0,0
    text={SetText=function(self,s)writes=writes+1;self.live=s end,
      GetText=function(self)return self.live end,GetFont=function()return true end,
      GetNumPoints=function(self)return self.n or 0 end,
      ClearAllPoints=function(self) self.n=0;anchors=anchors+1 end,
      SetPoint=function(self,...) self.n=1;self.pt={...} end,
      GetPoint=function(self) return unpack(self.pt) end}
    parent={values={},bar={},state={show=true,progressType='timed',triggernum=1},states={},
        AnchorSubRegion=Private.aurabarAnchor}
    parent.states[3]=parent.state
    parentData={uid='abc',triggers={{}}}
    local selfPoint='CENTER'; function setOwn(v) selfPoint=v end
    data={anchor_point='CENTER'}
    region={text_text='%p',everyFrameFormatters={}}
    """+part(sub,'  function region:ConfigureTextUpdate()', '  function region:ConfigureSubscribers()')+
    part(sub,'  region.Anchor = function(self, tick)', '  region.SetXOffset = function')+"""
    function configure(symbol,threshold,legacy)
      local t={[symbol..'_time_format']=0,[symbol..'_time_legacy_floor']=legacy,
        [symbol..'_time_dynamic_threshold']=threshold,[symbol..'_time_precision']=1}
      region.text_text='%'..symbol
      region.subTextFormatters={[symbol]=defs.timed.CreateFormatter(symbol,function(k)return t[k]end,false,parentData)}
      region:ConfigureTextUpdate()
    end
    function step(remaining)
      -- Advance the clock, not the expiration, in ordinary countdowns.
      local previous=Now
      if remaining<=125 then Now=200-remaining end
      parent.state.expirationTime=remaining<=125 and 200 or Now+remaining
      parent.state.duration=12
      local expected=Private.ReplacePlaceHolders(region.text_text,parent,nil,false,region.subTextFormatters)
      region:FrameTick()
      Now=previous
      parent.state.expirationTime=Now+remaining
      assert(text.live==expected,'unexpected text at '..remaining..': '..tostring(text.live)..' vs '..expected)
    end
    configure('p',0,true)
    """)
    if lab:
        lua.execute("""
        MortoizeLuaLab={}; L=MortoizeLuaLab; result={}
        function L:Result(id,title,status,detail)result[id]={status,detail} end
        function L:InCombat()return false end
        local n=0
        function debugprofilestop() n=n+0.001;return n end
        """)
        lua.execute(lab)
        lua.execute("L:BeginMeter('addons_profile')")
    else:
        lua.execute(METER+";MortoizeLabMeter.profile=true")
    return lua


def add_subscribers(lua):
    # The stock dispatcher, including first/last subscription callbacks.
    source=(ROOT/'WeakAuras/SubscribableObject.lua').read_text('utf-8-sig')
    sub=(ROOT/'WeakAuras/SubRegionTypes/SubText.lua').read_text('utf-8-sig')
    lua.execute("""
    local TableHasAnyEntries=function(t)return next(t)~=nil end
    local CopyTable=function(t)
      local r={}
      for k,v in pairs(t) do r[k]=type(v)=='table' and {} or v end
      return r
    end
    local tinsert,tremove=table.insert,table.remove
    Private.tIndexOf=function(t,v)
      for i,x in ipairs(t)do if x==v then return i end end
    end
    """+source[source.index('local SubscribableObject ='):]+"""
    events=Private.CreateSubscribableObject()
    parent.subRegionEvents=events
    parent.state.expirationTime=Now+10
    parent.state.duration=10
    statusChanges=0
    events:SetOnSubscriptionStatusChanged("FrameTick",function()statusChanges=statusChanges+1 end)
    function region:Show()self.visible=true end
    function region:Hide()self.visible=false end
    function region:IsShown()return self.visible end
    """+fixture.section(sub,'  function region:ConfigureSubscribers()', '  region.text_text = data.text_text')+
    fixture.section(sub,'  function region:SetVisible(visible)','  function region:Color('))
    return lua


def spell_icon(engine):
    lua=add_subscribers(prepare(engine))
    lua.execute("""
    parentData.regionType='icon'
    spell={type='spell',event='Cooldown Progress (Spell)',genericShowOn='showAlways'}
    parentData.triggers={{trigger=spell}}
    parent.AnchorSubRegion=Private.iconAnchor
    parent.icon={}
    function ready()
      parent.state={show=true,progressType='timed',triggernum=1,duration=0,expirationTime=0}
      events:Notify('Update')
    end
    ready()
    configure('p',0,true)
    region:SetVisible(true)
    """)
    return lua


class Cases:
    def test_timer_profile_zero_active_paused_hidden_unknown_and_old_lab(self):
        spell_icon(self.engine).execute("""
        local m=MortoizeLabMeter
        local received={}
        function m:TextState(uid,kind)
          assert(uid=='abc');received[#received+1]=kind
        end
        ready()
        assert(not events:HasSubscribers('FrameTick'))
        for i=1,20 do events:Notify('FrameTick') end
        assert(#received==1 and received[1]=='zero')
        parent.state.expirationTime=Now+600;parent.state.duration=600
        events:Notify('Update');events:Notify('FrameTick');assert(#received==2 and received[2]=='active')
        m.phaseSample=true
        events:Notify('FrameTick');assert(received[3]=='active')
        parent.state.paused=true;parent.state.remaining=6.9
        events:Notify('Update');assert(received[4]=='paused' and text.live=='6')
        region:SetVisible(false);assert(received[5]=='hidden')
        parent.state={show=true,progressType='timed'}
        region:SetVisible(true);assert(received[6]=='unknown')
        parent.state.show=false;events:Notify('Update');assert(received[7]=='hidden')
        m.profile=false;ready();assert(#received==7)
        m.profile=true;m.TextState=function()error('meter failure')end
        ready();assert(text.live=='' and not events:HasSubscribers('FrameTick'))
        m.TextState=nil;parent.state.duration=12;parent.state.expirationTime=Now+12
        events:Notify('Update');assert(text.live=='12')
        MortoizeLabMeter=nil;events:Notify('FrameTick');assert(text.live=='12')
        """)

    def test_army_and_horn_minute_boundaries_and_same_second_changes(self):
        spell_icon(self.engine).execute("""
        local function check()
          local expected=Private.ReplacePlaceHolders('%p',parent,nil,false,region.subTextFormatters)
          events:Notify('FrameTick')
          assert(text.live==expected and text.pt[2]==parent.icon)
        end
        for _,floor in ipairs({true,false}) do
          configure('p',0,floor);region:ConfigureSubscribers()
          for _,duration in ipairs({600,20}) do
            parent.state={show=true,progressType='timed',duration=duration,expirationTime=1000}
            Now=1000-duration;events:Notify('Update')
            local before=counts.text_format_reuse or 0
            for i=0,duration*12 do
              Now=1000-duration+i/12;check()
            end
            assert(counts.text_format_reuse-before>duration*9)
            ready();assert(text.live=='' and not events:HasSubscribers('FrameTick'))
          end
          parent.state={show=true,progressType='timed',duration=600,expirationTime=1000}
          events:Notify('Update')
          for _,remaining in ipairs({120.001,120,119.999,61.001,61,60.999,60.0001,60,59.999,0.1,0,-0.1}) do
            Now=1000-remaining;check()
          end
          Now=900.3;check();check()
          local n=counts.text_format_reuse
          parent.state.stacks=2;check()
          parent.state.modRate=1.5;check()
          parent.state.expirationTime=1000.1;check()
          parent.state.duration=300;check()
          parent.state={show=true,progressType='timed',duration=300,expirationTime=1000.1,stacks=2,modRate=1.5}
          check()
          parent.state.paused=true;parent.state.remaining=99.8;check()
          parent.state.paused=false;check()
          events:Notify('Update');check()
          region:SetVisible(false);region:SetVisible(true);check()
          assert(counts.text_format_reuse==n)
          check();assert(counts.text_format_reuse==n+1)
        end
        """)

    def test_short_timer_state_updates_reset_reuse_and_preserve_custom_text(self):
        spell_icon(self.engine).execute("""
        local s=parent.state
        s.duration=20;s.expirationTime=Now+19.7
        events:Notify('Update')
        events:Notify('FrameTick')
        for _,patch in ipairs({{stacks=2},{modRate=.5},{expirationTime=Now+19.4},{paused=true,remaining=19.2}}) do
          for k,v in pairs(patch)do s[k]=v end
          local n=counts.text_format_reuse or 0
          events:Notify('Update');events:Notify('FrameTick')
          assert(text.live=='19' and (counts.text_format_reuse or 0)==n)
          events:Notify('FrameTick');assert(counts.text_format_reuse==n+1)
        end
        region.text_text='Cooldown %p';region:ConfigureTextUpdate()
        region:ConfigureSubscribers()
        local n=counts.text_format_reuse
        for i=1,10 do events:Notify('FrameTick') end
        assert(text.live=='Cooldown 19' and counts.text_format_reuse==n)
        """)

    def test_live_spell_show_omitted_mixed_trigger_switch_and_recovery(self):
        spell_icon(self.engine).execute("""
        local custom={type='custom'}
        parentData.triggers={{trigger=custom},{trigger=spell}}
        configure('p',0,true);region:ConfigureSubscribers()
        local function set(src,i,shown)
          parent.state={trigger=src,triggernum=i,show=shown,progressType='timed',duration=0,expirationTime=0}
          events:Notify('Update')
        end
        set(spell,2)
        assert(text.live=='' and events:HasSubscribers('Update') and not events:HasSubscribers('FrameTick'))
        set(custom,1);assert(events:HasSubscribers('FrameTick'))
        set(spell,1);assert(events:HasSubscribers('FrameTick'))
        set(nil,2);assert(events:HasSubscribers('FrameTick'))
        set(spell,2,false);assert(events:HasSubscribers('FrameTick'))
        set(spell,2);assert(not events:HasSubscribers('FrameTick'))
        parent.state.duration=40;parent.state.expirationTime=Now+31
        events:Notify('Update');assert(text.live=='31' and #events.events.FrameTick==1)
        parent.state.expirationTime=Now+29
        events:Notify('FrameTick');assert(text.live=='29')
        set(spell,2);assert(text.live=='' and not events:HasSubscribers('FrameTick'))
        """)

    def test_six_live_runes_keep_independent_grace_and_ready_lifecycles(self):
        spell_icon(self.engine).execute("""
        parentData.regionType='aurabar';parent.AnchorSubRegion=Private.aurabarAnchor
        for slot=1,6 do
          local rune={type='unit',event='Death Knight Rune',use_rune=true,rune=slot,genericShowOn='showAlways'}
          local grace={type='custom'}
          parentData.triggers={{trigger=rune},{trigger={}}, {trigger=grace}}
          parent.state={trigger=rune,triggernum=1,duration=0,expirationTime=0,progressType='timed'}
          parent.states={[1]=parent.state,[3]={trigger=grace,triggernum=3,duration=2.5,
            expirationTime=Now+2.5,progressType='timed'}}
          configure('p',0,true);region:ConfigureSubscribers()
          assert(not events:HasSubscribers('FrameTick') and text.live=='')
          local w=writes
          for i=1,120 do events:Notify('FrameTick') end
          assert(writes==w)
          configure('3.p',60,true);region:ConfigureSubscribers()
          assert(events:HasSubscribers('FrameTick') and text.live=='2.5')
          configure('p',0,true);region:ConfigureSubscribers()
          assert(not events:HasSubscribers('FrameTick') and text.live=='')
          parent.state.duration=10;parent.state.expirationTime=Now+10
          events:Notify('Update');assert(text.live=='10' and #events.events.FrameTick==1)
          parent.state.expirationTime=Now+8.9
          events:Notify('FrameTick');assert(text.live=='8')
          rune.use_rune=false;parent.state.duration=0;parent.state.expirationTime=0
          events:Notify('Update');assert(events:HasSubscribers('FrameTick'))
        end
        """)

    def test_target_debuff_absent_shapes_preserve_custom_update_and_sibling(self):
        spell_icon(self.engine).execute("""
        local aura={type='aura2',unit='target',matchesShowOn='showAlways'}
        parentData.triggers={{trigger=aura}}
        parent.customTextFunc=function()end
        local custom,sibling=0,0
        Private.RunCustomTextFunc=function()custom=custom+1;return {} end
        events:AddSubscriber('FrameTick',{FrameTick=function() sibling=sibling+1 end})
        parent.state={trigger=aura,triggernum=1,active=false,duration=0,expirationTime=math.huge,progressType='timed'}
        configure('p',3,true);region:ConfigureSubscribers()
        assert(custom==1 and text.live=='' and #events.events.FrameTick==1)
        for i=1,10 do events:Notify('FrameTick') end
        assert(sibling==10)
        parent.values.customTextUpdated=false
        parent.state.active=true;parent.state.duration=12;parent.state.expirationTime=Now+2.4
        events:Notify('Update');assert(custom==2 and #events.events.FrameTick==2 and text.live=='2.4')
        parent.state.expirationTime=Now+2.1;events:Notify('FrameTick')
        assert(sibling==11 and text.live=='2.1')
        parent.state.duration=nil;parent.state.expirationTime=math.huge
        parent.state.progressType=nil;parent.state.active=false
        events:Notify('Update');assert(text.live=='' and #events.events.FrameTick==1)
        parent.state.active=true;events:Notify('Update');assert(#events.events.FrameTick==2)
        parent.state.active=false;aura.unit='player'
        events:Notify('Update');assert(#events.events.FrameTick==2)
        """)

    def test_ready_spell_suspends_only_its_tick_and_restarts_immediately(self):
        spell_icon(self.engine).execute("""
        assert(text.live=='' and writes==1 and not events:HasSubscribers('FrameTick'))
        assert(events:HasSubscribers('Update'))
        for i=1,720 do events:Notify('FrameTick') end
        assert(anchors==1 and writes==1 and not counts.text_reuse)
        for i=1,8 do
          parent.state.duration=20;parent.state.expirationTime=Now+20
          events:Notify('Update')
          assert(text.live=='20' and #events.events.FrameTick==1)
          events:Notify('Update');assert(#events.events.FrameTick==1)
          parent.state.expirationTime=Now+18.9
          events:Notify('FrameTick');assert(text.live=='18')
          ready()
          assert(text.live=='' and not events:HasSubscribers('FrameTick'))
          assert(#events.events.Update==1)
        end
        region:SetVisible(false)
        assert(not events:HasSubscribers('Update'))
        parent.state.duration=9;parent.state.expirationTime=Now+9
        region:SetVisible(true)
        assert(text.live=='9' and #events.events.FrameTick==1)
        """)

    def test_ready_spell_guards_and_other_subscribers(self):
        spell_icon(self.engine).execute("""
        local n=0
        local peer={FrameTick=function()n=n+1 end}
        events:AddSubscriber('FrameTick',peer)
        for _,patch in ipairs({{paused=true},{duration=3},{expirationTime=Now+5},{p=1},
          {progressType='static'},{show=false}}) do
          ready();assert(#events.events.FrameTick==1)
          for k,v in pairs(patch)do parent.state[k]=v end
          events:Notify('Update')
          assert(#events.events.FrameTick==2)
          events:Notify('FrameTick')
        end
        assert(n==6)
        ready();assert(#events.events.FrameTick==1)
        spell.use_trackcharge=true;configure('p',0,true);region:ConfigureSubscribers()
        assert(#events.events.FrameTick==2)
        spell.use_trackcharge=false;spell.type='custom';configure('p',0,true);region:ConfigureSubscribers()
        assert(#events.events.FrameTick==2)
        spell.type='spell';parentData.triggers[2]={};configure('p',0,true);region:ConfigureSubscribers()
        assert(#events.events.FrameTick==2)
        parentData.triggers[2]=nil;configure('p',0,true);region:ConfigureSubscribers()
        assert(#events.events.FrameTick==1)
        WeakAuras.ReplaceRaidMarkerSymbols=function(s)return s end
        ready();assert(#events.events.FrameTick==2)
        """)

    def test_blood_rune_visibility_releases_ticks_and_refreshes_on_show(self):
        add_subscribers(prepare(self.engine)).execute("""
        region:SetVisible(false)
        assert(not events:HasSubscribers("FrameTick") and writes==0)
        region:SetVisible(true);assert(text.live=='10' and writes==1)
        region:SetVisible(true)
        assert(#events.events.FrameTick==1 and #events.events.Update==1 and statusChanges==1)
        region:SetVisible(false)
        assert(not events:HasSubscribers("FrameTick") and not events:HasSubscribers("Update"))
        assert(statusChanges==2)
        local before=writes
        parent.state.expirationTime=Now+4
        events:Notify("FrameTick");events:Notify("Update")
        assert(writes==before and text.live=='10')
        region:SetVisible(true);assert(writes==before+1 and text.live=='4')
        region:SetVisible(false);configure('3.p',60,true);region:ConfigureSubscribers()
        parent.states[3]={show=true,progressType='timed',duration=2.5,expirationTime=Now+2.5}
        events:Notify("FrameTick");assert(text.live=='4')
        region:SetVisible(true);assert(text.live=='2.5')
        parent.states[3].expirationTime=Now+1.6
        events:Notify("FrameTick");assert(text.live=='1.6')
        region:SetVisible(false);parent.states[3].show=false
        region:SetVisible(true);assert(text.live=='')
        """)

    def test_hidden_rune_does_not_repeat_or_unsubscribe_sibling(self):
        add_subscribers(prepare(self.engine)).execute("""
        local n=0
        local other={FrameTick=function()n=n+1 end}
        events:AddSubscriber("FrameTick",other)
        for i=1,16 do
          region:SetVisible(true)
          parent.state.expirationTime=Now+5
          events:Notify("FrameTick")
          assert(text.live=='5' and #events.events.FrameTick==2)
          region:SetVisible(false)
          local w=writes
          parent.state.expirationTime=Now+8
          events:Notify("FrameTick");events:Notify("Update")
          assert(writes==w and #events.events.FrameTick==1 and #events.events.Update==0)
        end
        assert(n==32 and statusChanges==1)
        events:RemoveSubscriber("FrameTick", other);assert(statusChanges==2)
        """)

    def test_player_name_single_read_and_realm_fallback(self):
        lua=fixture.vm(self.engine)
        source=(ROOT/'WeakAuras/WeakAuras.lua').read_text('utf-8-sig')
        lua.execute("""
        local n,realm=0,nil
        function UnitName(unit)
          n=n+1
          if unit=='player' then return 'mine',realm end
          return 'other'
        end
        """+fixture.section(source,'  local ownRealm = select(2, UnitName("player"))','  function WeakAuras.UnitNameWithRealmCustomName(')+"""
        n=0
        for i=1,100 do local a,b=WeakAuras.UnitNameWithRealm('player');assert(a=='mine' and b=='') end
        assert(n==100)
        realm='server'
        local name,r=WeakAuras.UnitNameWithRealm('player')
        assert(n==101 and r=='server' and name=='mine')
        realm=nil
        name,r=WeakAuras.UnitNameWithRealm('target')
        assert(n==102 and r=='server' and name=='other')
        """)

    def test_numeric_reuse_respects_external_marker_replacements(self):
        prepare(self.engine).execute("""
        step(9.8);step(9.7)
        assert(markerCalls()==0 and text.live=='9')
        local stock=WeakAuras.ReplaceRaidMarkerSymbols
        WeakAuras.ReplaceRaidMarkerSymbols=function(s)return s..' external' end
        region:FrameTick();assert(text.live=='9 external')
        WeakAuras.ReplaceRaidMarkerSymbols=stock
        step(9.6);assert(markerCalls()==0 and text.live=='9')
        step(8.7);assert(markerCalls()==0)
        configure('3.p',60,true);step(2.4);assert(markerCalls()==0 and text.live=='2.4')
        parent.states[3].p=3.1;step(2.3);assert(markerCalls()==1 and text.live=='3.1')
        parent.states[3].p=nil;region:Update();assert(markerCalls()==2)
        """)

    def test_exact_bucket_boundaries_and_invalidation(self):
        prepare(self.engine).execute("""
        for i=1,60 do step(10.99-i*.01) end
        assert(writes==1 and anchors==1 and counts.text_format_reuse==59 and counts.text_anchor_reuse==59)
        for _,n in ipairs({10,9.9999,9,8.999,0.9,0.01,0,-1,60,60.0001,61,125,math.huge})do step(n)end
        parent.state.paused=true;parent.state.remaining=4.2;step(100)
        parent.state.remaining=3.99;step(100)
        parent.state.p=32.4;step(100)
        parent.state.show=false;step(100)
        parent.state.show=true;parent.state.p=nil;parent.state.paused=false
        parent.state.progressType='static';parent.state.value=12.3;step(100)
        parent.state.progressType='timed';step(8.9)
        region.subTextFormatters.p=function()return 'override' end;step(8.7)
        assert(text.live=='override')
        """)

    def test_precision_and_other_placeholders_never_bucketed(self):
        prepare(self.engine).execute("""
        for _,symbol in ipairs({'3.p','p'})do
          configure(symbol,60,true)
          for i=1,110 do step(10-i*.01)end
        end
        timePoint=true;configure('p',0,true);step(20.3);step(20.2)
        assert(writes>=20 and not counts.text_format_reuse)
        """)

    def test_live_anchor_reuse_and_repair(self):
        prepare(self.engine).execute("""
        for _,fn in ipairs({Private.iconAnchor, Private.aurabarAnchor}) do
          parent.AnchorSubRegion=fn
          parent.inner={};parent.outer={};parent.icon={}
          for _,k in ipairs({'CENTER','LEFT','RIGHT','TOPLEFT','BOTTOMRIGHT','TOP','BOTTOM','TOPRIGHT','BOTTOMLEFT'}) do
            Private.point_types[k]=true
            setOwn(k)
            for _,prefix in ipairs({'','INNER_',fn==Private.iconAnchor and 'OUTER_' or 'ICON_'}) do
              data.anchor_point=prefix..k
              region.text_anchorXOffset=3;region.text_anchorYOffset=-1
              region:Anchor(false)
              local expected=text.pt
              local n=anchors
              for i=1,60 do assert(region:Anchor(true)) end
              assert(anchors==n)
              text.pt={unpack(expected)};text.pt[4]=99
              region:Anchor(true)
              assert(anchors==n+1)
              for i=1,5 do assert(expected[i]==text.pt[i],prefix..k..i..tostring(expected[i]).."/"..tostring(text.pt[i])) end
              region.text_anchorYOffset=0
              region:Anchor(true)
              assert(anchors==n+2)
            end
          end
        end
        """)

    def test_icon_rune_tap_and_death_and_decay_live_target_and_threshold(self):
        prepare(self.engine).execute("""
        parent.AnchorSubRegion=Private.iconAnchor;parent.icon={}
        step(12.8);step(12.1)
        assert(text.pt[2]==parent.icon and anchors==1 and writes==1)
        parent.icon={};step(12.1);assert(text.pt[2]==parent.icon and anchors==2)
        text.pt[1]='TOP';step(12.1);assert(anchors==3)
        text.n=2;step(12.1);assert(anchors==4)
        data.anchor_point='INNER_CENTER';parent.inner={}
        step(12.1);step(12.1);assert(text.pt[2]==parent.inner and anchors==5)
        data.anchor_point='CENTER'
        configure('p',3,true)
        local before=counts.text_format_reuse
        step(3.9);step(3.2);step(3);assert(text.live=='3')
        step(2.999);assert(text.live=='3.0')
        step(2.91);assert(text.live=='2.9')
        step(.01);step(0);step(-1)
        assert(counts.text_format_reuse==before+2 and anchors==6)
        """)

    def test_ceil_and_trigger_qualified_state_transitions(self):
        prepare(self.engine).execute("""
        configure('p',0,false);step(.01);step(.02)
        assert(text.live=='1' and counts.text_format_reuse==1)
        step(1);step(1.001);step(59.99);step(60);step(60.01)
        configure('3.p',60,true)
        parent.states={[3]={progressType='timed',paused=true,remaining=4.83,show=true}}
        step(9);assert(text.live=='4.8')
        parent.states[3].remaining=4.69;step(9);assert(text.live=='4.7')
        parent.states[3].show=false;step(9);assert(text.live=='')
        parent.states={};step(9);assert(text.live=='')
        parent.states={[3]={progressType='timed',paused=true,remaining=2.57,p=12.48}}
        step(9);assert(text.live=='12.5')
        parent.states[3].p=nil;step(9);assert(text.live=='2.6')
        parent.states[3].progressType='static';parent.states[3].value=16
        step(9);assert(text.live=='16')
        region.text_text='CD %3.p';step(9);assert(text.live=='CD 16')
        """)

    def test_empty_text_nil_readback_external_write_and_clear(self):
        prepare(self.engine).execute("""
        text.GetText=function(self) if self.live~='' then return self.live end end
        step(3);step(0);step(-1);step(-2);assert(writes==2)
        text.live='foreign';step(-3);assert(writes==3 and text.live=='')
        step(2);assert(writes==4 and text.live=='2')
        text.live=nil;step(2);assert(writes==5 and text.live=='2')
        """)

    def test_all_rune_templates_match_generic_replacement(self):
        prepare(self.engine).execute("""
        for _,sym in ipairs({'3.p','p'})do
          for _,floor in ipairs({true,false})do
            for _,threshold in ipairs({0,3,60})do
              configure(sym,threshold,floor)
              for i=0,1081 do
                step(61-i/72)
                step(12-i/72)
              end
              for i=0,720 do step(10-i/72) end
            end
          end
        end
        assert(anchors==1 and counts.text_anchor_reuse==34619)
        """)

    def test_live_anchor_repair_dynamic_and_external_changes(self):
        prepare(self.engine).execute("""
        step(9);step(9)
        text.pt[4]=33;step(9);assert(anchors==2 and text.pt[4]==0)
        region.text_anchorYOffset=1;step(9);assert(anchors==3 and text.pt[5]==1)
        data.anchor_point='INNER_CENTER';step(9);assert(anchors==3)
        parent.bar={};step(9);assert(anchors==4 and text.pt[2]==parent.bar)
        text.n=2;step(9);assert(anchors==5)
        data.anchor_point='RIGHT';step(9);step(9);assert(anchors==6 and text.pt[3]=="RIGHT")
        text.GetPoint=nil;data.anchor_point='CENTER';step(9);step(9);assert(anchors==8)
        local old=parent.AnchorSubRegion
        parent.AnchorSubRegion=function(...)return old(...)end
        text.GetPoint=function(self)return unpack(self.pt)end
        step(9);step(9);assert(anchors==10)
        """)

    def test_sampling_balanced_and_fault_isolation(self):
        prepare(self.engine).execute("""
        local m=MortoizeLabMeter
        local phases={}
        function m:PhaseStart(uid,key)
          if uid~='abc' or phases.open then bad=bad+1 end
          phases.open=key;return key
        end
        function m:PhaseFinish(k)
          if phases.open~=k then bad=bad+1 end
          phases[k]=(phases[k] or 0)+1;phases.open=nil
        end
        step(8.5);assert(not next(phases))
        m.phaseSample=true;step(8.4);step(7.5)
        assert(phases.format==2 and phases.anchor==2 and phases.get==1 and phases.set==1 and bad==0)
        m.profile=false;step(6.5);assert(phases.format==2)
        m.profile=true;m.PhaseStart=function()error('fault')end;step(5.5)
        m.PhaseStart=function()return 1 end;m.PhaseFinish=function()error('fault')end;step(4.5)
        MortoizeLabMeter=nil;step(3.5);step(3.4)
        """)


class Lua51(Cases,unittest.TestCase):
    engine='lua51'


class LuaJIT(Cases,unittest.TestCase):
    engine='luajit21'


if __name__=='__main__':
    unittest.main()
