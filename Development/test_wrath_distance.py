"""Actual optional unit-center distance service in Lua 5.1 and LuaJIT.

Native API values and clocks are modeled. No native performance, combat reach,
world-position age or live-client acceptance is established by these tests.
"""
import argparse
import importlib
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(os.environ.get("WA_TEST_ROOT", Path(__file__).resolve().parents[1]))
SOURCE = "WeakAuras/WrathClassicAPI.lua"

MOCK = r'''
Private={}
World={guids={player='P',target='T',focus='F',party1='Q',raid40='R'},exists={},visible={},
 positions={player={0,0,0,0},target={3,4,12,0},focus={-3,-4,-12,0},party1={3,4,0,0},raid40={0,0,5,0}},
 positionReads=0,guidReads=0,clockReads=0,clock=100}
function Pack(...)return {n=select('#',...),...}end
function GetTime()
 World.clockReads=World.clockReads+1
 if World.times then return World.times[World.clockReads]end
 return World.clock
end
function UnitGUID(unit)
 World.guidReads=World.guidReads+1
 if World.guidHook then World.guidHook(unit)end
 return World.guids[unit]
end
function UnitExists(unit)
 if World.existsOverride then return World.existsOverride(unit)end
 return World.guids[unit]~=nil and World.exists[unit]~=false
end
function UnitIsVisible(unit)
 if World.visibleOverride then return World.visibleOverride(unit)end
 return World.guids[unit]~=nil and World.visible[unit]~=false
end
function UnitPosition(unit)
 World.positionReads=World.positionReads+1
 if World.positionHook then World.positionHook(unit,World.positionReads)end
 if World.positionOverride then return World.positionOverride(unit)end
 local p=World.positions[unit]
 if p then return unpack(p,1,p.n or 4)end
end
function Forbidden()error('Unrelated API called')end
GetPlayerFacing=Forbidden;UnitFacing=Forbidden;GetUnitFacing=Forbidden
UnitCanAttack=Forbidden;UnitIsDeadOrGhost=Forbidden
GetInventoryItemID=Forbidden;GetItemInfo=Forbidden;GetItemInfoInstant=Forbidden
IsSpellInRange=Forbidden;CheckInteractDistance=Forbidden;SendAddonMessage=Forbidden
CreateFrame=Forbidden;RequestInspect=Forbidden
C_SwingTimer=nil;Enum=nil;C_Item=nil;C_Spell=nil
function GetDistance(unit)return Private.GetWrathUnitDistance(unit)end
function AssertUnknown(unit,expected)
 local result=Pack(GetDistance(unit));assert(result.n==2 and result[1]==nil and result[2]==expected,tostring(result[2]))
end
function AssertDistance(unit,planar,spatial)
 local value,reason=GetDistance(unit);assert(type(value)=='table'and reason=='OK',tostring(reason))
 assert(math.abs(value.distance2D-planar)<.000001 and math.abs(value.distance3D-spatial)<.000001)
 assert(value.sampleTime==World.clock or World.times and value.sampleTime==World.times[2])
 assert(value.kind=='unitCenter');local count=0
 for key in pairs(value)do assert(key=='distance2D'or key=='distance3D'or key=='sampleTime'or key=='kind');count=count+1 end
 assert(count==4);return value
end
function AssertDisplayDistance(unit,planar,spatial)
 local value,reason=Private.GetWrathDisplayDistance(unit)
 assert(type(value)=='table'and reason=='OK',tostring(reason))
 assert(math.abs(value.distance2D-planar)<.000001 and math.abs(value.distance3D-spatial)<.000001)
 assert(value.sampleTime<=World.clock and World.clock-value.sampleTime<.1 and value.kind=='unitCenter')
 local count=0;for key in pairs(value)do assert(key=='distance2D'or key=='distance3D'or key=='sampleTime'or key=='kind');count=count+1 end
 assert(count==4);return value
end
function AssertDisplayUnknown(unit,expected)
 local raw=GetDistance;GetDistance=Private.GetWrathDisplayDistance
 AssertUnknown(unit,expected);GetDistance=raw
end
'''


class Cases:
    engine = None

    def vm(self, source=None):
        lua = importlib.import_module("lupa." + self.engine).LuaRuntime(unpack_returned_tuples=True)
        lua.execute(MOCK)
        lua.execute(source or (ROOT / SOURCE).read_text("utf-8-sig"), "WeakAuras", lua.globals().Private)
        return lua

    def check(self, code):
        self.vm().execute(code)

    def consumer_vm(self):
        lua = self.vm()
        lua.execute("""Private.ExecEnv={}
          WeakAuras={L=setmetatable({},{__index=function(_,k)return k end})}
          World.legacyMin=5;World.legacyMax=8;World.rangeCalls={}
          local library={GetRange=function(_,unit,visible)
            World.rangeCalls[#World.rangeCalls+1]=Pack(unit,visible)
            return World.legacyMin,World.legacyMax
          end}
          function LibStub(name)assert(name=='LibRangeCheck-2.0');return library end
        """)
        public = (ROOT / "WeakAuras/AuraEnvironment.lua").read_text("utf-8-sig")
        start = public.index("function WeakAuras.GetWrathTargetRange(")
        end = public.index("local L =", start)
        lua.execute("local Private=Private\n" + public[start:end])
        prototypes = (ROOT / "WeakAuras/Prototypes.lua").read_text("utf-8-sig")
        start = prototypes.index('local LibRangeCheck = LibStub("LibRangeCheck-2.0")')
        end = prototypes.index("local RangeCacheStrings =", start)
        lua.execute(prototypes[start:end])
        start = prototypes.index('  ["Range Check"] = {')
        end = prototypes.index('  ["Money"] = {', start)
        definitions = lua.execute("local L=WeakAuras.L\nreturn {" + prototypes[start:end] + "}")
        lua.globals().RangePrototype = definitions["Range Check"]
        generic = (ROOT / "WeakAuras/GenericTrigger.lua").read_text("utf-8-sig")
        start = generic.index("function TestForTriState(trigger, arg)")
        end = generic.index("function Private.EndEvent(", start)
        construct = lua.execute("""local Private,WeakAuras=Private,WeakAuras
          local tinsert,tconcat=table.insert,table.concat
          local TestForTriState,TestForToggle,TestForLongString,TestForMultiSelect
          local ConstructTest,ConstructFunction
        """ + generic[start:end] + "\nreturn ConstructFunction")
        lua.globals().Construct = construct
        lua.execute("""function BuildRange(unit,operator,range)
          return assert(loadstring(Construct(RangePrototype,{unit=unit or 'target',use_range=true,
            range_operator=operator or '<=',range=range or '8'})))()
        end""")
        return lua

    def test_exact_planar_and_vertical_3d_distance(self):
        self.check("AssertDistance('target',5,13);AssertDistance('focus',5,13);AssertDistance('raid40',0,5)")

    def test_friendly_party_raid_and_self_do_not_require_facing_or_attack_apis(self):
        self.check("GetPlayerFacing=nil;UnitCanAttack=nil;AssertDistance('party1',5,5);AssertDistance('player',0,0)")

    def test_exact_zero_and_close_distances_are_valid(self):
        self.check("World.positions.target={0,0,0,0};AssertDistance('target',0,0);World.positions.target={.1,0,0,0};AssertDistance('target',.1,.1)")

    def test_same_guid_alias_is_valid_without_exposing_identity(self):
        self.check("World.guids.target='P';World.positions.target={0,0,0,0};AssertDistance('target',0,0)")

    def test_arbitrary_valid_unit_token_has_no_hardcoded_target_dependency(self):
        self.check("World.guids['party1target']='X';World.positions['party1target']={0,0,9,0};AssertDistance('party1target',0,9)")

    def test_result_is_fresh_copy_and_never_annotates_borrowed_positions(self):
        self.check("""local p=World.positions.target;local a=AssertDistance('target',5,13);a.distance3D=999
         local b=AssertDistance('target',5,13);assert(not rawequal(a,b)and World.positionReads==8 and p.unit==nil and p.GUID==nil and p.distance3D==nil)""")

    def test_no_hidden_cache_or_scan_is_started(self):
        self.check("World.positions.target={6,8,0,0};AssertDistance('target',10,10);World.positions.target={0,0,2,0};AssertDistance('target',0,2);assert(World.positionReads==8)")

    def test_invalid_units_are_rejected_before_native_calls(self):
        self.check("""for _,value in ipairs({false,7,{},''})do AssertUnknown(value,'INVALID_UNIT')end
         AssertUnknown(nil,'INVALID_UNIT');assert(World.positionReads==0 and World.guidReads==0)""")

    def test_absent_or_partial_position_and_clock_capabilities(self):
        for pre in ("UnitPosition=nil", "UnitPosition=17", "GetTime=nil", "GetTime={}"):
            with self.subTest(pre=pre):
                self.check(pre + ";AssertUnknown('target','UNSUPPORTED');assert(World.positionReads==0)")

    def test_absent_or_partial_identity_capabilities(self):
        for pre in ("UnitGUID=nil", "UnitGUID=17", "UnitExists=nil", "UnitIsVisible={}"):
            with self.subTest(pre=pre):
                self.check(pre + ";AssertUnknown('target','IDENTITY_UNAVAILABLE');assert(World.positionReads==0)")

    def test_missing_unit_or_player_cannot_publish_native_distance(self):
        self.check("AssertUnknown('absent','NO_UNIT');World.exists.player=false;AssertUnknown('target','NO_UNIT');assert(World.positionReads==0)")

    def test_presence_accepts_native_boolean_and_numeric_one_but_not_false_zero_or_bad_types(self):
        self.check("World.existsOverride=function()return 1 end;World.visibleOverride=function()return 1 end;AssertDistance('target',5,13)")
        for value in ("false", "nil", "0", "'true'", "math.huge", "0/0"):
            with self.subTest(value=value):
                self.check("World.existsOverride=function()return " + value + " end;AssertUnknown('target','NO_UNIT')")

    def test_hidden_unit_or_player_is_unknown_even_with_coordinates(self):
        self.check("World.visible.target=false;AssertUnknown('target','NOT_VISIBLE');World.visible.target=true;World.visible.player=false;AssertUnknown('target','NOT_VISIBLE');assert(World.positionReads==0)")

    def test_malformed_visibility_does_not_count_as_visible(self):
        for value in ("false", "nil", "0", "'true'", "math.huge", "0/0"):
            with self.subTest(value=value):
                self.check("World.visibleOverride=function()return " + value + " end;AssertUnknown('target','NOT_VISIBLE')")

    def test_invalid_player_or_unit_guid_is_unknown(self):
        for unit in ("player", "target"):
            for value in ("false", "''", "17"):
                with self.subTest(unit=unit, value=value):
                    self.check("World.guids['" + unit + "']=" + value + ";AssertUnknown('target','IDENTITY_UNAVAILABLE')")

    def test_cross_map_is_unknown_and_map_zero_is_valid(self):
        self.check("AssertDistance('target',5,13);World.positions.target[4]=1;AssertUnknown('target','DIFFERENT_MAP')")

    def test_typed_exact_four_return_contract(self):
        for row in ("{3,4,12,n=3}", "{3,4,12,0,'extra',n=5}", "{3,4,12,false}", "{3,4,12,-1}", "{3,4,12,.5}"):
            with self.subTest(row=row):
                self.check("World.positions.target=" + row + ";AssertUnknown('target','POSITION_UNAVAILABLE')")

    def test_nonfinite_or_nonnumeric_coordinate_never_reaches_result(self):
        for key in range(1, 5):
            for value in ("0/0", "math.huge", "-math.huge", "false", "'0'"):
                with self.subTest(key=key, value=value):
                    self.check("World.positions.target[" + str(key) + "]=" + value + ";AssertUnknown('target','POSITION_UNAVAILABLE')")

    def test_nil_and_false_position_returns_are_unknown(self):
        self.check("World.positionOverride=function()return nil end;AssertUnknown('target','POSITION_UNAVAILABLE');World.positionOverride=function()return false end;AssertUnknown('target','POSITION_UNAVAILABLE')")

    def test_overflowed_distance_is_unknown(self):
        self.check("World.positions.target={1e308,1e308,1e308,0};AssertUnknown('target','POSITION_UNAVAILABLE')")

    def test_negative_coordinates_remain_valid(self):
        self.check("World.positions.target={-3,-4,-12,0};AssertDistance('target',5,13)")

    def test_player_and_target_movement_during_snapshot_are_unknown(self):
        for unit, tick in (("player", 3), ("target", 4)):
            with self.subTest(unit=unit):
                self.check("World.positionHook=function(u,n)if n==" + str(tick) + " then World.positions['" + unit + "'][1]=World.positions['" + unit + "'][1]+1 end end;AssertUnknown('target','UNSTABLE_SNAPSHOT')")

    def test_map_change_during_second_read_is_unknown(self):
        self.check("World.positionHook=function(u,n)if n==3 then World.positions.player[4]=1 end end;AssertUnknown('target','UNSTABLE_SNAPSHOT')")

    def test_player_and_target_guid_rebinds_during_read_are_unknown(self):
        for unit in ("player", "target"):
            with self.subTest(unit=unit):
                self.check("World.positionHook=function(u,n)if n==4 then World.guids['" + unit + "']='NEW' end end;AssertUnknown('target','UNIT_CHANGED')")

    def test_visibility_or_existence_loss_during_read_is_unknown(self):
        self.check("World.positionHook=function(u,n)if n==4 then World.visible.target=false end end;AssertUnknown('target','UNIT_CHANGED')")
        self.check("World.positionHook=function(u,n)if n==4 then World.exists.target=false end end;AssertUnknown('target','UNIT_CHANGED')")

    def test_fractional_clock_and_finished_sample_time(self):
        self.check("World.times={100,100.000001};AssertDistance('target',5,13)")

    def test_backward_slow_or_nonfinite_finished_clock_is_unknown(self):
        for value in ("99.9", "100.31", "0/0", "math.huge", "false"):
            with self.subTest(value=value):
                self.check("World.times={100," + value + "};AssertUnknown('target','UNSTABLE_SNAPSHOT')")

    def test_nonfinite_start_time_is_unknown(self):
        self.check("World.times={0/0,100};AssertUnknown('target','POSITION_UNAVAILABLE')")

    def test_throwing_native_reader_returns_bounded_reason_not_error_text(self):
        for pre in ("World.positionOverride=function()error('PRIVATE COORDINATES MUST NOT LEAK')end", "UnitGUID=function()error('PRIVATE GUID')end", "GetTime=function()error('PRIVATE TIME')end"):
            with self.subTest(pre=pre):
                self.check(pre + ";AssertUnknown('target','API_ERROR')")

    def test_failed_capability_can_recover_on_next_call(self):
        self.check("local original=UnitPosition;UnitPosition=nil;AssertUnknown('target','UNSUPPORTED');UnitPosition=original;AssertDistance('target',5,13)")

    def test_repeated_valid_reads_do_not_expose_or_cache_native_rows(self):
        self.check("for i=1,20 do World.positions.target={i,0,0,0};AssertDistance('target',i,i)end;assert(World.positionReads==80)")

    def test_removing_cross_map_guard_is_detected(self):
        source = (ROOT / SOURCE).read_text("utf-8-sig")
        guard = 'if player[4] ~= other[4] then return nil, "DIFFERENT_MAP" end'
        self.assertIn(guard, source)
        with self.assertRaises(Exception):
            self.vm(source.replace(guard, "")).execute("World.positions.target[4]=1;AssertUnknown('target','DIFFERENT_MAP')")

    def test_removing_postread_guid_guard_is_detected(self):
        source = (ROOT / SOURCE).read_text("utf-8-sig")
        guard = "if playerGUID ~= currentPlayer or unitGUID ~= currentUnit then"
        self.assertIn(guard, source)
        with self.assertRaises(Exception):
            self.vm(source.replace(guard, "if false then")).execute("World.positionHook=function(u,n)if n==4 then World.guids.target='NEW'end end;AssertUnknown('target','UNIT_CHANGED')")

    def test_dropping_vertical_distance_is_detected(self):
        source = (ROOT / SOURCE).read_text("utf-8-sig")
        expression = "local squared3D = squared2D + z * z"
        self.assertIn(expression, source)
        with self.assertRaises(Exception):
            self.vm(source.replace(expression, "local squared3D = squared2D")).execute("AssertDistance('target',5,13)")

    def test_display_reuses_less_than_100ms_but_returns_independent_records(self):
        self.check("""local a=AssertDisplayDistance('target',5,13);a.distance3D=999;a.kind='caller edit'
          local b=AssertDisplayDistance('target',5,13);assert(not rawequal(a,b)and World.positionReads==4)""")

    def test_raw_reader_remains_uncached_and_separate_from_display_cache(self):
        self.check("""AssertDisplayDistance('target',5,13);World.positions.target={6,8,24,0}
          AssertDistance('target',10,26);AssertDisplayDistance('target',5,13);assert(World.positionReads==8)""")

    def test_display_expiry_is_bounded_and_refreshes_new_distance(self):
        self.check("""AssertDisplayDistance('target',5,13);World.positions.target={6,8,24,0}
          World.clock=100.099;AssertDisplayDistance('target',5,13);assert(World.positionReads==4)
          World.clock=100.100001;AssertDisplayDistance('target',10,26);assert(World.positionReads==8)""")

    def test_display_steady_60hz_only_samples_positions_about_ten_times_per_second(self):
        self.check("""for frame=0,60 do World.clock=100+frame/60;AssertDisplayDistance('target',5,13)end
          assert(World.positionReads<=44 and World.positionReads>=28,tostring(World.positionReads))""")

    def test_display_target_rebind_bypasses_cache_immediately(self):
        self.check("""AssertDisplayDistance('target',5,13);World.clock=100.01;World.guids.target='OTHER';World.positions.target={6,8,24,0}
          AssertDisplayDistance('target',10,26);assert(World.positionReads==8)""")

    def test_display_player_rebind_bypasses_cache_immediately(self):
        self.check("""AssertDisplayDistance('target',5,13);World.clock=100.01;World.guids.player='OTHER';World.positions.player={3,4,0,0}
          AssertDisplayDistance('target',0,12);assert(World.positionReads==8)""")

    def test_display_visibility_and_existence_guards_run_on_every_access(self):
        for field in ("visible", "exists"):
            with self.subTest(field=field):
                reason = "NOT_VISIBLE" if field == "visible" else "NO_UNIT"
                self.check("AssertDisplayDistance('target',5,13);World.clock=100.01;World." + field + ".target=false;AssertDisplayUnknown('target','" + reason + "');assert(World.positionReads==4);World." + field + ".target=true;World.positions.target={6,8,24,0};AssertDisplayDistance('target',10,26);assert(World.positionReads==8)")

    def test_display_native_function_identity_changes_invalidate_cache(self):
        for name in ("UnitPosition", "UnitGUID", "UnitExists", "UnitIsVisible", "GetTime"):
            with self.subTest(name=name):
                self.check("AssertDisplayDistance('target',5,13);local original=" + name + ";" + name + "=function(...)return original(...)end;World.positions.target={6,8,24,0};AssertDisplayDistance('target',10,26);assert(World.positionReads==8)")

    def test_display_raw_reader_identity_change_invalidates_cache(self):
        self.check("""AssertDisplayDistance('target',5,13);local original=Private.GetWrathUnitDistance
          Private.GetWrathUnitDistance=function(...)return original(...)end
          World.positions.target={6,8,24,0};AssertDisplayDistance('target',10,26);assert(World.positionReads==8)""")

    def test_display_api_absence_clears_old_cache_before_recovery(self):
        for name in ("UnitPosition", "GetTime"):
            with self.subTest(name=name):
                self.check("AssertDisplayDistance('target',5,13);local original=" + name + ";" + name + "=nil;AssertDisplayUnknown('target','UNSUPPORTED');" + name + "=original;World.positions.target={6,8,24,0};AssertDisplayDistance('target',10,26);assert(World.positionReads==8)")

    def test_display_bad_or_backward_clock_clears_cache(self):
        for value in ("false", "0/0", "math.huge", "99"):
            with self.subTest(value=value):
                self.check("AssertDisplayDistance('target',5,13);World.clock=" + value + ";AssertDisplayUnknown('target','UNSTABLE_SNAPSHOT');World.clock=100.01;World.positions.target={6,8,24,0};AssertDisplayDistance('target',10,26);assert(World.positionReads==8)")

    def test_display_bad_snapshot_is_unknown_and_immediately_retryable(self):
        self.check("""AssertDisplayDistance('target',5,13);World.clock=100.11;World.positions.target[1]=false
          AssertDisplayUnknown('target','POSITION_UNAVAILABLE');World.positions.target={6,8,24,0}
          AssertDisplayDistance('target',10,26)""")

    def test_display_does_not_cache_unknown_as_false_or_zero(self):
        self.check("""AssertDisplayUnknown('missing','NO_UNIT');assert(World.positionReads==0)
          World.guids.missing='NEW';World.positions.missing={0,0,0,0};AssertDisplayDistance('missing',0,0);assert(World.positionReads==4)""")

    def test_display_maximum_64_unit_keys_and_recently_used_key_is_preserved(self):
        self.check("""for n=1,65 do World.guids['u'..n]='G'..n;World.positions['u'..n]={n,0,0,0}end
          for n=1,64 do AssertDisplayDistance('u'..n,n,n)end;assert(World.positionReads==256)
          AssertDisplayDistance('u1',1,1);AssertDisplayDistance('u65',65,65);assert(World.positionReads==260)
          AssertDisplayDistance('u1',1,1);assert(World.positionReads==260)
          AssertDisplayDistance('u2',2,2);assert(World.positionReads==264)""")

    def test_display_function_change_during_snapshot_cannot_populate_cache(self):
        self.check("""local original=UnitPosition
          World.positionHook=function(u,n)if n==4 then UnitPosition=function(...)return original(...)end end end
          AssertDisplayUnknown('target','UNSTABLE_SNAPSHOT');World.positionHook=nil
          AssertDisplayDistance('target',5,13);assert(World.positionReads==8)""")

    def test_display_throwing_guard_is_bounded_and_old_cache_is_not_replayed(self):
        self.check("""AssertDisplayDistance('target',5,13);World.guidHook=function()error('PRIVATE MUST NOT LEAK')end
          AssertDisplayUnknown('target','API_ERROR');World.guidHook=nil;World.positions.target={6,8,24,0}
          AssertDisplayDistance('target',10,26);assert(World.positionReads==8)""")

    def test_actual_public_wrapper_exposes_arbitrary_unit_distance_without_facing(self):
        self.consumer_vm().execute("""assert(type(WeakAuras.GetWrathUnitDistance)=='function')
          local value,reason=WeakAuras.GetWrathUnitDistance('party1')
          assert(value and value.distance3D==5 and value.kind=='unitCenter'and reason=='OK')""")

    def test_actual_range_trigger_stores_additive_distance_without_changing_hitbox_decision(self):
        self.consumer_vm().execute("""local fn=BuildRange('target','<=','8');local state={}
          assert(fn(state,'FRAME_UPDATE'))
          assert(state.minRange==5 and state.maxRange==8 and state.nativeDistance==13 and state.nativeDistanceKind=='unitCenter')
          assert(World.positionReads==4 and #World.rangeCalls==1)
          assert(World.rangeCalls[1][1]=='target'and World.rangeCalls[1][2]==true)
          local found;for _,arg in pairs(RangePrototype.args)do if arg.name=='range'then found=arg end end
          assert(found and found.conditionTest(state,8,'<=')==true and found.conditionTest(state,5,'>=')==true)
          World.legacyMax=9;assert(fn(state,'FRAME_UPDATE')==false)
        """)

    def test_actual_compiler_clears_native_state_on_partial_api_and_recovers(self):
        self.consumer_vm().execute("""local fn=BuildRange();local state={};assert(fn(state,'FRAME_UPDATE')and state.nativeDistance==13)
          local original=UnitPosition;UnitPosition=nil;state.changed=false
          assert(fn(state,'FRAME_UPDATE')and state.minRange==5 and state.maxRange==8)
          assert(state.nativeDistance==nil and state.nativeDistanceKind==nil and state.changed)
          UnitPosition=original;assert(fn(state,'FRAME_UPDATE')and state.nativeDistance==13)
        """)

    def test_actual_compiler_handles_missing_or_partial_public_wrapper(self):
        for value in ("nil", "17"):
            with self.subTest(value=value):
                self.consumer_vm().execute("WeakAuras.GetWrathDisplayDistance=" + value + ";local fn=BuildRange();local state={};assert(fn(state,'FRAME_UPDATE')and state.minRange==5 and state.maxRange==8 and state.nativeDistance==nil)")

    def test_actual_compiler_clears_hidden_and_midread_rebound_native_distance(self):
        self.consumer_vm().execute("""local fn=BuildRange();local state={};assert(fn(state,'FRAME_UPDATE')and state.nativeDistance==13)
          World.visible.target=false;assert(fn(state,'FRAME_UPDATE')and state.nativeDistance==nil)
          World.visible.target=true;World.positionReads=0
          World.positionHook=function(u,n)if n==4 then World.guids.target='OTHER'end end
          assert(fn(state,'FRAME_UPDATE')and state.nativeDistance==nil and state.nativeDistanceKind==nil)
        """)

    def test_actual_compiler_supports_friendly_party_and_zero_self_distance(self):
        self.consumer_vm().execute("""local fn=BuildRange('party1');local state={};assert(fn(state,'FRAME_UPDATE'))
          assert(state.unit=='party1'and state.nativeDistance==5 and state.minRange==5 and state.maxRange==8)
          World.legacyMin=0;World.legacyMax=0;fn=BuildRange('player','<=','0');state={}
          assert(fn(state,'FRAME_UPDATE')and state.nativeDistance==0 and state.nativeDistanceKind=='unitCenter')
        """)

    def test_getrange_and_checkrange_keep_complete_legacy_contract_with_native_api(self):
        self.consumer_vm().execute("""local minimum,maximum=WeakAuras.GetRange('target',false)
          assert(minimum==5 and maximum==8 and World.rangeCalls[1][2]==false)
          assert(WeakAuras.CheckRange('target',8,'<=')==true and WeakAuras.CheckRange('target',9,'>=')==false)
          assert(World.positionReads==0,'legacy bounds must not request center coordinates')
        """)

    def test_actual_compiler_uses_bounded_display_cache_without_changing_state_60hz(self):
        self.consumer_vm().execute("""local fn=BuildRange();local state={};assert(fn(state,'FRAME_UPDATE')and state.nativeDistance==13)
          state.changed=false;World.clock=100.02;assert(fn(state,'FRAME_UPDATE'))
          assert(state.changed==false and state.nativeDistanceSampleTime==100 and World.positionReads==4)
          World.clock=100.11;assert(fn(state,'FRAME_UPDATE')and state.nativeDistanceSampleTime==100.11 and state.changed)
          assert(World.positionReads==8)
        """)


class Lua51Distance(Cases, unittest.TestCase):
    engine = "lua51"


class LuaJITDistance(Cases, unittest.TestCase):
    engine = "luajit21"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--root", type=Path)
    args, rest = parser.parse_known_args()
    if args.root:
        ROOT = args.root.resolve()
    unittest.main(argv=[sys.argv[0]] + rest)
