"""Native-first compatibility through actual WA dispatch and custom states.

Both real Lua engines execute product source. Native API behavior is modeled;
this suite does not claim native C timings, live UI or gameplay acceptance.
"""
import sys
import unittest
from pathlib import Path
import wrath_cleu_fixture as fixture

EVENTS = [
    "SWING_DAMAGE", "SWING_MISSED", "SPELL_DAMAGE", "SPELL_PERIODIC_DAMAGE",
    "RANGE_DAMAGE", "SPELL_HEAL", "SPELL_PERIODIC_HEAL", "SPELL_DRAIN",
    "SPELL_MISSED", "SPELL_PERIODIC_MISSED", "SPELL_DISPEL", "SPELL_STOLEN",
    "SPELL_INTERRUPT", "SPELL_AURA_APPLIED", "SPELL_AURA_REMOVED",
    "SPELL_AURA_REFRESH", "SPELL_AURA_APPLIED_DOSE", "SPELL_AURA_REMOVED_DOSE",
    "SPELL_CAST_START", "SPELL_CAST_SUCCESS", "SPELL_CAST_FAILED",
    "SPELL_EXTRA_ATTACKS", "UNIT_DIED", "SPELL_RESURRECT", "UNKNOWN_EVENT",
]

# Historical minimum-payload examples now all remain unknown without a full
# supplied callback: native-only context is unqualified in helper contract 1.
# Full legacy-args callbacks keep their original payload/arity semantics.
NATIVE_ONLY = {
    "SWING_DAMAGE": [125], "SWING_MISSED": ["MISS"], "UNIT_DIED": [],
    "SPELL_DAMAGE": [133, "Spell", 4, 125], "SPELL_PERIODIC_DAMAGE": [133, "Spell", 4, 125],
    "RANGE_DAMAGE": [133, "Spell", 4, 125], "SPELL_HEAL": [133, "Spell", 4, 125],
    "SPELL_PERIODIC_HEAL": [133, "Spell", 4, 125], "SPELL_DRAIN": [133, "Spell", 4, 125],
    "SPELL_EXTRA_ATTACKS": [133, "Spell", 4, 2],
    "SPELL_MISSED": [133, "Spell", 4, "MISS"], "SPELL_PERIODIC_MISSED": [133, "Spell", 4, "MISS"],
    "RANGE_MISSED": [133, "Spell", 4, "MISS"], "SPELL_CAST_FAILED": [133, "Spell", 4, "BAD_FACING"],
    "SPELL_DISPEL": [133, "Spell", 4, 456], "SPELL_STOLEN": [133, "Spell", 4, 456],
    "SPELL_INTERRUPT": [133, "Spell", 4, 456],
    "SPELL_AURA_APPLIED": [133, "Spell", 4, "BUFF"], "SPELL_AURA_REMOVED": [133, "Spell", 4, "DEBUFF"],
    "SPELL_AURA_REFRESH": [133, "Spell", 4, "BUFF"],
    "SPELL_AURA_APPLIED_DOSE": [133, "Spell", 4, "BUFF", 2],
    "SPELL_AURA_REMOVED_DOSE": [133, "Spell", 4, "DEBUFF", 1],
    "SPELL_CAST_START": [133, "Spell", 4], "SPELL_CAST_SUCCESS": [133, "Spell", 4],
    "SPELL_INSTAKILL": [133, "Spell", 4], "SPELL_RESURRECT": [133, "Spell", 4],
}


class Cases:
    engine = None

    def setUp(self):
        self.lua = fixture.adapter_vm(self.engine)

    def check(self, code):
        self.lua.execute(code)
        self.assertEqual(len(self.lua.globals().Test.errors), 0)

    def test_native_first_dispatches_once_to_actual_custom_state(self):
        self.check("""Test.Add('a','SPELL_DAMAGE');local a=Test.Legacy('SPELL_DAMAGE',133,'Spell',4,125,-1,4,0,0,5)
          Test.SetNative(a);Test.Ingress(a);local s=Test.State('a')
          assert(s.count==1 and s.event=='COMBAT_LOG_EVENT_UNFILTERED'and Equal(s.payload,a))
          assert(Test.calls==1 and Test.updated.a==1 and Test.active==nil)""")

    def test_all_subtypes_and_unknown_subtype_keep_exact_legacy_payload(self):
        self.lua.globals().Kinds = self.lua.table_from(EVENTS)
        self.check("""for i,kind in ipairs(Kinds)do
            Test.Add('case'..i,kind);local a=Test.Legacy(kind,133,'Spell',4,90,7,16,21,22,9,false)
            Test.SetNative(a);Test.Ingress(a);assert(Equal(Test.State('case'..i).payload,a),kind)
          end;assert(Test.calls==#Kinds)""")

    def test_unavailable_partial_empty_and_throwing_getter_keep_ingress(self):
        self.check("""Test.Add('a','SPELL_DAMAGE');local a=Test.Legacy('SPELL_DAMAGE',133,'Spell',4,125)
          CombatLogGetCurrentEventInfo=nil;Test.Ingress(a);assert(Test.calls==0)
          for _,mode in ipairs({'empty','nil','partial','error'})do
            Test.SetNative(a);Test.nativeMode=mode;Test.Ingress(a)
            assert(Equal(Test.State('a').payload,a),mode)
          end;assert(Test.State('a').count==5)""")

    def test_namespace_getter_is_supported_without_global(self):
        self.check("""Test.Add('a','UNIT_DIED');local a=Test.Legacy('UNIT_DIED');Test.SetNative(a)
          C_CombatLog={GetCurrentEventInfo=CombatLogGetCurrentEventInfo};CombatLogGetCurrentEventInfo=nil
          Test.Ingress(a);assert(Test.calls==1 and Equal(Test.State('a').payload,a))""")

    def test_stale_header_same_header_wrong_payload_and_truncation_fallback(self):
        self.check("""local a=Test.Legacy('SPELL_DAMAGE',133,'Spell',4,125,-1,4,0,0,5)
          for _,index in ipairs({1,2,4,5,6,8,9,10,12,15,20})do
            Test.SetNative(a);local n=Test.Modern(a);n[index]=type(n[index])=='number'and 999 or'OTHER'
            Test.GetNative=function()return unpack(n,1,n.n)end
            local got=Pack(Private.GetCombatLogEventInfo(unpack(a,1,a.n)));assert(Equal(got,a),index)
          end
          local n=Test.Modern(a);n.n=11;CombatLogGetCurrentEventInfo=function()return unpack(n,1,n.n)end
          assert(Equal(Pack(Private.GetCombatLogEventInfo(unpack(a,1,a.n))),a))""")

    def test_internal_and_each_trailing_nil_preserve_full_arity(self):
        self.check("""Test.Add('a','SPELL_DAMAGE')
          for _,index in ipairs({3,4,6,7,9,10,11,12,13,14,15,16,17})do
            local a=Test.Legacy('SPELL_DAMAGE',133,'Spell',4,125,-1,4,0,0,5,false);a[index]=nil
            Test.SetNative(a);Test.Ingress(a);assert(Equal(Test.State('a').payload,a),index)
          end
          for n=0,4 do local a=Test.Legacy('SPELL_DAMAGE',133,'Spell',4,125,nil,nil);a.n=a.n+n
            Test.SetNative(a);Test.Ingress(a);assert(Equal(Test.State('a').payload,a),n)
          end""")

    def test_malformed_native_header_types_do_not_replace_legacy(self):
        self.check("""local a=Test.Legacy('SPELL_DAMAGE',133,'Spell',4,125)
          for _,index in ipairs({1,2,3,4,5,6,7,8,9,10,11})do
            local n=Test.Modern(a);n[index]={};CombatLogGetCurrentEventInfo=function()return unpack(n,1,n.n)end
            assert(Equal(Pack(Private.GetCombatLogEventInfo(unpack(a,1,a.n))),a),index)
          end
          local n=Test.Modern(a);n[6]=0/0;CombatLogGetCurrentEventInfo=function()return unpack(n,1,n.n)end
          assert(Equal(Pack(Private.GetCombatLogEventInfo(unpack(a,1,a.n))),a))
          for _,i in ipairs({6,7,10,11})do n=Test.Modern(a);n[i]=1.5
            assert(Equal(Pack(Private.GetCombatLogEventInfo(unpack(a,1,a.n))),a))
          end""")

    def test_native_only_nonfinite_payload_or_over_budget_is_not_dispatched(self):
        self.check("""local a=Test.Legacy('SPELL_DAMAGE',133,'Spell',4,125);Test.SetNative(a)
          Test.native[15]=math.huge;assert(select('#',Private.GetCombatLogEventInfo())==0)
          Test.native=Test.Modern(a);Test.native.n=65;assert(select('#',Private.GetCombatLogEventInfo())==0)""")

    def test_native_only_callback_is_unknown_without_context_reference(self):
        self.check("""Test.Add('a','SPELL_DAMAGE');local a=Test.Legacy('SPELL_DAMAGE',133,'Spell',4,125)
          Test.SetNative(a);Test.Ingress(a,true)
          assert(Test.calls==0 and Test.State('a')==nil)""")

    def test_native_only_known_minimum_payloads_remain_unknown(self):
        for kind, payload in NATIVE_ONLY.items():
            with self.subTest(kind=kind):
                self.lua.globals().NativeKind = kind
                self.lua.globals().NativeTail = self.lua.table_from(payload)
                self.check("""Test.Add('minimum',NativeKind)
                  local a=Test.Legacy(NativeKind,unpack(NativeTail,1,#NativeTail));Test.SetNative(a);Test.Ingress(a,true)
                  assert(Test.State('minimum')==nil and Test.calls==0,NativeKind)""")

    def test_native_only_each_truncated_minimum_or_invalid_first_field_is_not_dispatched(self):
        for kind, payload in NATIVE_ONLY.items():
            if not payload:
                continue
            with self.subTest(kind=kind):
                self.lua.globals().NativeKind = kind
                self.lua.globals().NativeTail = self.lua.table_from(payload)
                self.check("""Test.states={};Test.Add('malformed',NativeKind)
                  local a=Test.Legacy(NativeKind,unpack(NativeTail,1,#NativeTail));Test.SetNative(a)
                  local full=Test.Modern(a)
                  local current
                  CombatLogGetCurrentEventInfo=function()Test.calls=Test.calls+1;return unpack(current,1,current.n)end
                  for n=11,full.n-1 do current=Copy(full);current.n=n
                    Test.Ingress(a,true);assert(Test.State('malformed')==nil,NativeKind..' partial '..n)
                  end
                  for index=12,full.n do current=Copy(full);current[index]=false
                    Test.Ingress(a,true);assert(Test.State('malformed')==nil,NativeKind..' invalid '..index)
                  end""")

    def test_native_only_unknown_schema_cannot_manufacture_dispatch(self):
        self.check("""for _,kind in ipairs({'UNKNOWN_EVENT','SPELL_UNKNOWN','SPELL_BUILDING_DAMAGE','ENVIRONMENTAL_DAMAGE'})do
          Test.Add('unknown',kind);local a=Test.Legacy(kind,133,'Spell',4,125)
          Test.SetNative(a);Test.Ingress(a,true);assert(Test.State('unknown')==nil,kind)
          Test.Ingress(a);assert(Test.State('unknown')and Equal(Test.State('unknown').payload,a))
          Test.states={}
        end""")

    def test_native_only_header_swing_has_no_custom_or_swing_effect_and_legacy_is_unchanged(self):
        self.check("""Test.Add('a','SWING_DAMAGE');WeakAuras.InitSwingTimer();local frame=Test.SwingFrame()
          local a=Test.Legacy('SWING_DAMAGE');Test.SetNative(a);Test.Ingress(a,true)
          assert(Test.State('a')==nil and select('#',Private.GetCombatLogEventInfo())==0)
          local duration,before=WeakAuras.GetSwingTimerInfo('main')
          frame.scripts.OnEvent(frame,'COMBAT_LOG_EVENT_UNFILTERED')
          local _,after=WeakAuras.GetSwingTimerInfo('main');assert(before==after)
          Test.Ingress(a);assert(Test.State('a')and Equal(Test.State('a').payload,a))""")

    def test_native_only_schema_rejects_bad_id_name_school_and_first_payload_values(self):
        self.check("""local cases={
          {'SPELL_DAMAGE',12,0},{'SPELL_DAMAGE',12,-1},{'SPELL_DAMAGE',12,1.5},
          {'SPELL_DAMAGE',13,''},{'SPELL_DAMAGE',13,17},
          {'SPELL_DAMAGE',14,-1},{'SPELL_DAMAGE',14,.5},{'SPELL_DAMAGE',14,'4'},
          {'SPELL_DAMAGE',15,-1},{'SPELL_DAMAGE',15,'125'},
          {'SWING_MISSED',12,''},{'SWING_MISSED',12,0},
          {'SPELL_MISSED',15,''},{'SPELL_MISSED',15,0},
          {'SPELL_DISPEL',15,0},{'SPELL_DISPEL',15,.5},
          {'SPELL_AURA_APPLIED',15,'OTHER'},{'SPELL_AURA_APPLIED_DOSE',16,0},
          {'SPELL_AURA_APPLIED_DOSE',16,1.5},
        }
        for _,case in ipairs(cases)do
          local a=Test.Legacy(case[1],133,'Spell',4,125,2);Test.SetNative(a)
          local packet=Test.Modern(a);packet[case[2]]=case[3]
          CombatLogGetCurrentEventInfo=function()return unpack(packet,1,packet.n)end
          assert(select('#',Private.GetCombatLogEventInfo())==0,case[1]..' index '..case[2])
          assert(Equal(Pack(Private.GetCombatLogEventInfo(unpack(a,1,a.n))),a))
        end""")

    def test_native_only_optional_tail_is_unknown_but_supplied_arity_is_preserved(self):
        self.check("""local a=Test.Legacy('SPELL_DAMAGE',133,'Spell',4,125,nil,false,nil,nil)
          Test.SetNative(a);assert(select('#',Private.GetCombatLogEventInfo())==0);assert(Equal(Pack(Private.GetCombatLogEventInfo(unpack(a,1,a.n))),a))
          a=Test.Legacy('UNIT_DIED');Test.SetNative(a);assert(select('#',Private.GetCombatLogEventInfo())==0);assert(Equal(Pack(Private.GetCombatLogEventInfo(unpack(a,1,a.n))),a))
          a=Test.Legacy('SWING_DAMAGE',.5,nil,false,nil);Test.SetNative(a)
          assert(select('#',Private.GetCombatLogEventInfo())==0);assert(Equal(Pack(Private.GetCombatLogEventInfo(unpack(a,1,a.n))),a))""")

    def test_short_ingress_gate_mutation_is_caught_by_actual_dispatch(self):
        source = (fixture.ROOT / 'WeakAuras/WrathClassicAPI.lua').read_text(encoding='utf-8-sig')
        self.assertIn('if count < 8 then return end', source)
        source = source.replace('if count < 8 then return end', '', 1)
        self.lua.eval("function(source)assert(loadstring(source))('WeakAuras',Private)end")(source)
        with self.assertRaisesRegex(Exception, 'fabricated partial callback'):
            self.lua.execute("""Test.Add('a','SWING_DAMAGE')
              Test.frame.scripts.OnEvent(Test.frame,'COMBAT_LOG_EVENT_UNFILTERED',42,'SWING_DAMAGE','P','Source',17,'T','Target')
              assert(Test.State('a')==nil,'fabricated partial callback')""")

    def test_two_identical_native_callbacks_are_not_deduplicated(self):
        self.check("""Test.Add('a','SWING_DAMAGE');local a=Test.Legacy('SWING_DAMAGE',125,-1)
          Test.SetNative(a);Test.Ingress(a);Test.Ingress(a)
          assert(Test.State('a').count==2 and Test.calls==2)""")

    def test_one_getter_for_many_aura_consumers_and_filtering(self):
        self.check("""for i=1,128 do Test.Add('a'..i,'SPELL_DAMAGE')end;Test.Add('not-matched','SPELL_HEAL')
          local a=Test.Legacy('SPELL_DAMAGE',133,'Spell',4,125);Test.SetNative(a);Test.Ingress(a)
          assert(Test.calls==1 and Test.State('not-matched')==nil)
          for i=1,128 do assert(Equal(Test.State('a'..i).payload,a))end
          assert(Test.State('a1')~=Test.State('a2'))""")

    def test_native_buffer_reuse_does_not_mutate_retained_aura_payload(self):
        self.check("""Test.Add('a','SPELL_DAMAGE');local a=Test.Legacy('SPELL_DAMAGE',133,'Spell',4,125)
          Test.SetNative(a);local before=Copy(Test.native);Test.Ingress(a);local first=Test.State('a').payload
          assert(Equal(Test.native,before));local b=Test.Legacy('SPELL_DAMAGE',999,'Other',4,888)
          Test.SetNative(b);Test.Ingress(b);assert(Equal(first,a)and Equal(Test.State('a').payload,b))""")

    def test_table_payload_falls_back_without_copying_legacy_identity(self):
        self.check("""local shared={value=17};local a=Test.Legacy('UNKNOWN_EVENT',shared,shared)
          Test.SetNative(a);local got=Pack(Private.GetCombatLogEventInfo(unpack(a,1,a.n)))
          assert(got.n==a.n and got[9]==shared and got[10]==shared and got[9]==got[10])""")

    def test_public_queued_custom_event_does_not_read_current_native_getter(self):
        self.check("""Test.AddOrdinary('queued','TEST_EVENT');CombatLogGetCurrentEventInfo=function()error('stale getter read')end
          WeakAuras.ScanEvents('TEST_EVENT','old-data',17);Test.PumpQueue()
          assert(Test.State('queued').payload[1]=='old-data'and Test.calls==0)""")

    def test_public_queued_cleu_uses_supplied_payload_without_rereading_getter(self):
        self.check("""Test.Add('queued','SPELL_DAMAGE');local a=Test.Legacy('SPELL_DAMAGE',133,'Spell',4,125)
          CombatLogGetCurrentEventInfo=function()error('getter outside callback')end
          WeakAuras.ScanEvents('COMBAT_LOG_EVENT_UNFILTERED',unpack(a,1,a.n));Test.PumpQueue()
          assert(Equal(Test.State('queued').payload,a))""")

    def test_paused_generic_system_does_not_read_native_getter(self):
        self.check("""Test.Add('a','SPELL_DAMAGE');local a=Test.Legacy('SPELL_DAMAGE',133,'Spell',4,125)
          Test.SetNative(a);Test.paused=true;Test.Ingress(a);assert(Test.calls==0 and Test.State('a')==nil)""")

    def test_actual_swing_callback_context_gate_then_supplied_native_event(self):
        self.check("""WeakAuras.InitSwingTimer();local f=Test.SwingFrame();assert(f)
          local a=Test.Legacy('SWING_DAMAGE',125,-1);Test.SetNative(a)
          local _,before=WeakAuras.GetSwingTimerInfo('main')
          f.scripts.OnEvent(f,'COMBAT_LOG_EVENT_UNFILTERED')
          local _,ignored=WeakAuras.GetSwingTimerInfo('main');assert(before==ignored and Test.calls==0)
          f.scripts.OnEvent(f,'COMBAT_LOG_EVENT_UNFILTERED',unpack(a,1,a.n))
          local duration,expires=WeakAuras.GetSwingTimerInfo('main');assert(duration==2 and expires==Now+2)
          assert(Test.calls==1)""")

    def test_parallel_generic_and_swing_callbacks_never_reuse_stale_native_packet(self):
        self.check("""Test.Add('a','SWING_DAMAGE');WeakAuras.InitSwingTimer();local f=Test.SwingFrame()
          local a=Test.Legacy('SWING_DAMAGE',125,-1);Test.SetNative(a);Test.Ingress(a)
          f.scripts.OnEvent(f,'COMBAT_LOG_EVENT_UNFILTERED',unpack(a,1,a.n))
          assert(Test.calls==2 and Test.State('a').count==1)
          Now=101;Test.Ingress(a);f.scripts.OnEvent(f,'COMBAT_LOG_EVENT_UNFILTERED',unpack(a,1,a.n))
          assert(Test.calls==4 and Test.State('a').count==2)""")

    def test_actual_heal_absorb_hook_uses_native_adapter_without_altering_owner(self):
        self.check("""local f=Test.InitAbsorb();local a=Test.Legacy('SPELL_AURA_APPLIED',133,'Spell',4,'DEBUFF')
          Test.SetNative(a);f.hooks.OnEvent(f,'COMBAT_LOG_EVENT_UNFILTERED')
          assert(Test.calls==0 and Test.healthPredictions==nil)
          f.hooks.OnEvent(f,'COMBAT_LOG_EVENT_UNFILTERED',unpack(a,1,a.n))
          assert(Test.calls==1 and Test.healthPredictions[1].guid=='T')
          a=Test.Legacy('SPELL_HEAL',133,'Spell',4,125,0,20);Test.SetNative(a)
          f.hooks.OnEvent(f,'COMBAT_LOG_EVENT_UNFILTERED',unpack(a,1,a.n))
          assert(Test.calls==2 and #Test.healthPredictions==2)
          assert(Test.healthPredictions[2].event=='UNIT_HEAL_ABSORB_AMOUNT_CHANGED')""")

    def test_direction_cardinals_and_body_heading_use_lua_radians(self):
        self.check("""local d,r=Private.GetWrathTargetDirection();assert(r=='OK'and d.half=='FRONT'and d.angleDegrees==0 and d.distance2D==10)
          World.heading=-math.pi/2;d=Private.GetWrathTargetDirection();assert(math.abs(d.angleDegrees-90)<0.001 and d.direction=='LEFT')
          World.heading=math.pi/2;d=Private.GetWrathTargetDirection();assert(math.abs(d.angleDegrees+90)<0.001 and d.direction=='RIGHT')
          World.heading=math.pi;d=Private.GetWrathTargetDirection();assert(math.abs(d.angleDegrees)==180 and d.half=='BACK')""")

    def test_direction_friendly_target_and_zero_negative_coordinates_and_map0(self):
        self.check("""World.attackable=false;World.playerPosition={-10,0,-5,0};World.targetPosition={0,0,5,0}
          local d,r=Private.GetWrathTargetDirection();assert(r=='OK'and d.half=='FRONT'and d.heightDifference==10)""")

    def test_direction_missing_shape_or_map_and_different_map_are_unknown(self):
        self.check("""World.missingMap=true;local d,r=Private.GetWrathTargetDirection();assert(not d and r=='POSITION_UNAVAILABLE')
          World.missingMap=false;World.targetPosition[4]=1;d,r=Private.GetWrathTargetDirection();assert(not d and r=='DIFFERENT_MAP')
          World.targetPosition[4]=nil;d,r=Private.GetWrathTargetDirection();assert(not d and r=='POSITION_UNAVAILABLE')""")

    def test_direction_retarget_during_position_read_never_returns_old_direction(self):
        self.check("""World.changeTargetOnRead=2;local d,r=Private.GetWrathTargetDirection();assert(not d and r=='TARGET_CHANGED')""")

    def test_direction_invisible_absent_and_unknown_identity(self):
        self.check("""World.visible=false;local d,r=Private.GetWrathTargetDirection();assert(not d and r=='NOT_VISIBLE')
          World.visible=true;World.exists=false;d,r=Private.GetWrathTargetDirection();assert(not d and r=='NO_TARGET')
          World.exists=true;World.target=nil;d,r=Private.GetWrathTargetDirection();assert(not d and r=='IDENTITY_UNAVAILABLE')""")

    def test_direction_unstable_positions_heading_and_long_sample(self):
        self.check("""World.moveOnRead=3;local d,r=Private.GetWrathTargetDirection();assert(not d and r=='UNSTABLE_SNAPSHOT')
          Test.ResetWorld();local reads=0;GetPlayerFacing=function()reads=reads+1;return reads==1 and 0 or 1 end
          d,r=Private.GetWrathTargetDirection();assert(not d and r=='UNSTABLE_SNAPSHOT')
          GetPlayerFacing=function()return 0 end;local t=0;GetTime=function()t=t+1;return t end
          d,r=Private.GetWrathTargetDirection();assert(not d and r=='UNSTABLE_SNAPSHOT')""")

    def test_direction_native_errors_and_nonfinite_coordinates_are_guarded(self):
        self.check("""World.positionError=true;local d,r=Private.GetWrathTargetDirection();assert(not d and r=='API_ERROR')
          World.positionError=false;World.targetPosition[1]=0/0;d,r=Private.GetWrathTargetDirection();assert(not d and r=='POSITION_UNAVAILABLE')
          World.targetPosition={10,0,math.huge,0};d,r=Private.GetWrathTargetDirection();assert(not d and r=='POSITION_UNAVAILABLE')
          World.targetPosition={10,0,1e308,0};World.playerPosition[3]=-1e308;d,r=Private.GetWrathTargetDirection();assert(not d)
          Test.ResetWorld();World.headingError=true;d,r=Private.GetWrathTargetDirection();assert(not d and r=='API_ERROR')""")

    def test_direction_near_zero_side_band_and_fresh_returned_record(self):
        self.check("""World.targetPosition={0,0,1,0};local d,r=Private.GetWrathTargetDirection();assert(not d and r=='TOO_CLOSE')
          World.targetPosition={0,10,1,0};d,r=Private.GetWrathTargetDirection();assert(r=='OK'and d.half=='SIDE')
          d.angleDegrees=999;local again=Private.GetWrathTargetDirection();assert(again~=d and again.angleDegrees==90)
          for _,key in ipairs({'player','target','playerGUID','targetGUID','x','y','z','map'})do assert(again[key]==nil)end""")

    def test_direction_and_range_absence_do_not_invent_legacy_data(self):
        self.check("""UnitPosition=nil;assert(select(2,Private.GetWrathTargetDirection())=='UNSUPPORTED')
          C_SwingTimer=nil;local value,r=Private.GetWrathTargetRange();assert(value==nil and r=='UNSUPPORTED')""")

    def test_range_true_false_nil_are_distinct_and_no_flag_is_changed(self):
        self.check("""local value,r=Private.GetWrathTargetRange();assert(value==true and r=='OK')
          World.range=false;value,r=Private.GetWrathTargetRange();assert(value==false and r=='OK')
          World.range=nil;value,r=Private.GetWrathTargetRange();assert(value==nil and r=='NO_RANGE_DATA')""")

    def test_range_enum_error_invalid_friendly_dead_or_retarget_returns_unknown(self):
        self.check("""Enum=nil;assert(select(2,Private.GetWrathTargetRange())=='ENUM_UNAVAILABLE')
          Enum={PlayerSwingType={MainHand=0}};World.rangeError=true;assert(select(2,Private.GetWrathTargetRange())=='API_ERROR')
          World.rangeError=false;World.range=1;assert(select(2,Private.GetWrathTargetRange())=='INVALID_RANGE')
          World.attackable=false;assert(select(2,Private.GetWrathTargetRange())=='NOT_ATTACKABLE')
          World.attackable=true;World.dead=true;assert(select(2,Private.GetWrathTargetRange())=='TARGET_DEAD')
          World.dead=false;World.rangeRetarget=true;assert(select(2,Private.GetWrathTargetRange())=='TARGET_CHANGED')""")

    def test_direction_exact_geometric_distances_and_world_heading_fields(self):
        self.check("""World.playerPosition={-4,-3,-5,0};World.targetPosition={-1,1,7,0};World.heading=-math.pi/2
          local d,r=Private.GetWrathTargetDirection();assert(r=='OK'and d.distance2D==5 and d.distance3D==13)
          assert(d.heightDifference==12 and d.distanceSquared==25)
          assert(math.abs(d.playerFacingRadians-3*math.pi/2)<1e-10)
          assert(math.abs(d.targetBearingRadians-math.atan(4/3))<1e-10)
          assert(d.targetFacing==nil and d.targetFacingRadians==nil and d.targetToPlayerFacing==nil)
          World.heading=World.heading+200*math.pi;d=Private.GetWrathTargetDirection()
          assert(d.playerFacingRadians>=0 and d.playerFacingRadians<2*math.pi)
          assert(d.targetBearingRadians>=0 and d.targetBearingRadians<2*math.pi)
          World.targetPosition[3]=1e200;d,r=Private.GetWrathTargetDirection()
          assert(d==nil and r=='POSITION_UNAVAILABLE')""")

    def test_unverified_facing_names_and_position_extra_returns_cannot_invent_target_yaw(self):
        self.check("""local calls=0;UnitFacing=function()calls=calls+1;return 1 end
          GetUnitFacing=function()calls=calls+1;error('unverified getter')end
          C_UnitInfo={GetFacing=function()calls=calls+1;return 2 end}
          local d,r=Private.GetWrathTargetDirection();assert(r=='OK'and calls==0)
          for _,key in ipairs({'targetFacing','targetFacingRadians','targetFacingDegrees',
            'targetToPlayerFacing','targetToPlayerFacingRadians','targetToPlayerFacingDegrees'})do assert(d[key]==nil)end
          World.targetPosition[1]=11;d=Private.GetWrathTargetDirection();assert(d and calls==0 and d.targetFacingRadians==nil)
          UnitPosition=function()return 1,2,3,0,1.5 end
          d,r=Private.GetWrathTargetDirection();assert(d==nil and r=='POSITION_UNAVAILABLE'and calls==0)""")

    def test_range_default_and_explicit_valid_selectors_use_real_enum_without_item_reads(self):
        self.check("""local calls={};C_SwingTimer.IsTargetWithinSwingRange=function(value)calls[#calls+1]=value;return true end
          GetInventoryItemID=function()error('melee unexpectedly read gear')end
          assert(Private.GetWrathTargetRange()==true)
          assert(Private.GetWrathTargetRange('MainHand')==true and Private.GetWrathTargetRange(0)==true)
          assert(Private.GetWrathTargetRange('OffHand')==true and Private.GetWrathTargetRange(1)==true)
          assert(#calls==5 and calls[1]==0 and calls[2]==0 and calls[3]==0 and calls[4]==1 and calls[5]==1)
          for _,bad in ipairs({false,{},-1,.5,3,'mainhand','ranged','Invalid'})do
            local value,reason=Private.GetWrathTargetRange(bad);assert(value==nil and reason=='INVALID_SWING_TYPE')
          end
          Enum.PlayerSwingType.MainHand=1;assert(select(2,Private.GetWrathTargetRange())=='ENUM_UNAVAILABLE')
          Enum.PlayerSwingType.Ranged=0;assert(select(2,Private.GetWrathTargetRange('Ranged'))=='ENUM_UNAVAILABLE')
          assert(#calls==5)""")

    def test_ranged_weapon_known_subclasses_use_selector2_and_tristate(self):
        self.check("""GetInventoryItemID=function(unit,slot)assert(unit=='player'and slot==18);return 123 end
          local subclass=2;C_Item={GetItemInfoInstant=function(id)
            return id,'localized','localized','INVTYPE_RANGEDRIGHT','icon',2,subclass
          end}
          local calls=0;C_SwingTimer.IsTargetWithinSwingRange=function(kind)
            calls=calls+1;assert(kind==2);return World.range
          end
          for _,class in ipairs({2,3,16,18,19})do subclass=class
            assert(Private.GetWrathTargetRange('Ranged')==true and Private.GetWrathTargetRange(2)==true)
          end
          World.range=false;local value,r=Private.GetWrathTargetRange(2);assert(value==false and r=='OK')
          World.range=nil;value,r=Private.GetWrathTargetRange(2);assert(value==nil and r=='NO_RANGE_DATA')
          assert(calls==12)""")

    def test_ranged_relic_sigil_totem_empty_and_partial_data_are_unknown_never_false(self):
        self.check("""local item=123;GetInventoryItemID=function()return item end
          local class,subclass,equip=4,7,'INVTYPE_RELIC'
          C_Item={GetItemInfoInstant=function(id)return id,'localized','localized',equip,'icon',class,subclass end}
          C_SwingTimer.IsTargetWithinSwingRange=function()error('invalid weapon was evaluated')end
          for _,relic in ipairs({7,8,9,10})do subclass=relic
            local value,r=Private.GetWrathTargetRange('Ranged');assert(value==nil and r=='NOT_RANGED_WEAPON')
          end
          class=2;subclass=0;equip='INVTYPE_RANGED';assert(select(2,Private.GetWrathTargetRange(2))=='NOT_RANGED_WEAPON')
          subclass=2;equip='INVTYPE_RELIC';assert(select(2,Private.GetWrathTargetRange(2))=='NOT_RANGED_WEAPON')
          item=nil;assert(select(2,Private.GetWrathTargetRange(2))=='NOT_RANGED_WEAPON')
          item=123;C_Item.GetItemInfoInstant=function()return 123,'type','sub','INVTYPE_RANGED','icon',2 end
          assert(select(2,Private.GetWrathTargetRange(2))=='RANGED_WEAPON_UNKNOWN')
          C_Item.GetItemInfoInstant=function()return 456,'type','sub','INVTYPE_RANGED','icon',2,2 end
          assert(select(2,Private.GetWrathTargetRange(2))=='RANGED_WEAPON_UNKNOWN')
          C_Item=nil;assert(select(2,Private.GetWrathTargetRange(2))=='RANGED_WEAPON_UNKNOWN')
          GetInventoryItemID=nil;assert(select(2,Private.GetWrathTargetRange(2))=='RANGED_WEAPON_UNKNOWN')""")

    def test_ranged_api_errors_target_and_weapon_rebinding_are_unknown_and_recover(self):
        self.check("""local item=123;GetInventoryItemID=function()return item end
          C_Item={GetItemInfoInstant=function(id)return id,'type','sub','INVTYPE_RANGED','icon',2,2 end}
          C_SwingTimer.IsTargetWithinSwingRange=function()item=456;return true end
          assert(select(2,Private.GetWrathTargetRange(2))=='EQUIPMENT_CHANGED')
          C_SwingTimer.IsTargetWithinSwingRange=function()World.target='OTHER';return true end
          assert(select(2,Private.GetWrathTargetRange(2))=='TARGET_CHANGED')
          C_SwingTimer.IsTargetWithinSwingRange=function()error('range fails')end
          assert(select(2,Private.GetWrathTargetRange(2))=='API_ERROR')
          C_Item.GetItemInfoInstant=function()error('metadata fails')end
          assert(select(2,Private.GetWrathTargetRange(2))=='API_ERROR')
          C_Item.GetItemInfoInstant=function(id)return id,'type','sub','INVTYPE_RANGED','icon',2,2 end
          C_SwingTimer.IsTargetWithinSwingRange=function()return true end
          assert(Private.GetWrathTargetRange(2)==true)
          local reads=0;GetInventoryItemID=function()reads=reads+1;if reads==2 then World.target='REBOUND'end;return item end
          assert(select(2,Private.GetWrathTargetRange(2))=='TARGET_CHANGED')""")


class Lua51(Cases, unittest.TestCase):
    engine = "lua51"


class LuaJIT(Cases, unittest.TestCase):
    engine = "luajit21"


if __name__ == "__main__":
    if "--root" in sys.argv:
        index = sys.argv.index("--root")
        fixture.ROOT = Path(sys.argv[index + 1]).resolve()
        del sys.argv[index:index + 2]
    unittest.main(verbosity=2)
