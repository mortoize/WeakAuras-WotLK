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
    """
    Private.aurabarAnchor=funcs.AnchorSubRegion
    Private.GetProgressSourceFor=function()if timePoint then return {1,'timer'}end end
    Private.point_types={CENTER=true,LEFT=true,RIGHT=true}
    WeakAuras.ReplaceRaidMarkerSymbols=function(s)return s end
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
    local selfPoint='CENTER'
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
      parent.state.expirationTime=Now+remaining
      parent.state.duration=12
      local expected=Private.ReplacePlaceHolders(region.text_text,parent,nil,false,region.subTextFormatters)
      region:FrameTick()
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


class Cases:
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
        configure('p',0,false);step(.01);step(.02)
        timePoint=true;configure('p',0,true);step(20.3);step(20.2)
        assert(writes>=20 and not counts.text_format_reuse)
        """)

    def test_live_anchor_repair_dynamic_and_external_changes(self):
        prepare(self.engine).execute("""
        step(9);step(9)
        text.pt[4]=33;step(9);assert(anchors==2 and text.pt[4]==0)
        region.text_anchorYOffset=1;step(9);assert(anchors==3 and text.pt[5]==1)
        data.anchor_point='INNER_CENTER';step(9);assert(anchors==3)
        parent.bar={};step(9);assert(anchors==4 and text.pt[2]==parent.bar)
        text.n=2;step(9);assert(anchors==5)
        data.anchor_point='RIGHT';step(9);step(9);assert(anchors==7)
        text.GetPoint=nil;data.anchor_point='CENTER';step(9);step(9);assert(anchors==9)
        local old=parent.AnchorSubRegion
        parent.AnchorSubRegion=function(...)return old(...)end
        text.GetPoint=function(self)return unpack(self.pt)end
        step(9);step(9);assert(anchors==11)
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
