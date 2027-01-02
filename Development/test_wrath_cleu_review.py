"""Independent adversarial review of the real native ingress and public readers.

Native behavior is modeled. These tests prove adapter behavior, not native C
cost, source freshness inside the client, rendering, or gameplay acceptance.
"""
import unittest
from pathlib import Path
from unittest.mock import patch
import wrath_cleu_fixture as fixture


class Cases:
    engine = None

    def setUp(self):
        self.lua = fixture.adapter_vm(self.engine)

    def check(self, code):
        self.lua.execute(code)
        self.assertEqual(len(self.lua.globals().Test.errors), 0)

    def test_native_only_header_without_required_payload_is_rejected(self):
        self.check("""for _,kind in ipairs({'SWING_DAMAGE','SWING_MISSED','SPELL_DAMAGE','RANGE_DAMAGE','SPELL_AURA_APPLIED'})do
          Test.SetNative(Test.Legacy(kind));assert(select('#',Private.GetCombatLogEventInfo())==0,kind)
          end""")

    def test_native_only_unknown_subtype_is_not_guessed(self):
        self.check("""Test.SetNative(Test.Legacy('UNRECOGNIZED_RETAIL_EVENT',1,'opaque',true))
          assert(select('#',Private.GetCombatLogEventInfo())==0)""")

    def test_legacy_provided_partial_payload_is_preserved_not_repaired(self):
        self.check("""Test.Add('a','SWING_DAMAGE');local a=Test.Legacy('SWING_DAMAGE')
          Test.SetNative(a);Test.Ingress(a);assert(Test.State('a').count==1 and Equal(Test.State('a').payload,a))""")

    def test_legacy_unknown_full_payload_with_internal_nil_keeps_arity(self):
        self.check("""local values={};for i=1,53 do values[i]=i end;values[1]=false;values[17]=nil;values[53]=nil
          local a=Test.Legacy('UNRECOGNIZED_EVENT',unpack(values,1,53));assert(a.n==61)
          Test.Add('a',a[2]);Test.SetNative(a);Test.Ingress(a)
          assert(Equal(Test.State('a').payload,a)and Test.State('a').payload.n==61 and Test.calls==1)""")

    def test_native_only_payloadless_unit_died_has_unqualified_callback_context(self):
        self.check("""Test.Add('a','UNIT_DIED');local a=Test.Legacy('UNIT_DIED');Test.SetNative(a);Test.Ingress(a,true)
          assert(Test.State('a')==nil and Test.calls==0);Test.Ingress(a);assert(Equal(Test.State('a').payload,a))""")

    def test_invalid_native_payload_falls_back_to_supplied_legacy_once(self):
        self.check("""Test.Add('a','SPELL_DAMAGE');local a=Test.Legacy('SPELL_DAMAGE',133,'Spell',4,125)
          Test.SetNative(a);Test.GetNative=function()return 42,'SPELL_DAMAGE',false,'P','Source',17,1,'T','Target',18,2,{},'Spell',4,125 end
          Test.Ingress(a);assert(Test.State('a').count==1 and Equal(Test.State('a').payload,a))""")

    def test_callback_capture_survives_native_replacement_before_queue(self):
        self.check("""Test.AddOrdinary('queued','CAPTURED_CLEU');local data=Test.Add('capture','SPELL_DAMAGE')
          data.triggerFunc=function(states,event,...)WeakAuras.ScanEvents('CAPTURED_CLEU',...);return false end
          local a=Test.Legacy('SPELL_DAMAGE',133,'Spell',4,125,nil,false,nil)
          Test.SetNative(a);Test.Ingress(a);Test.SetNative(Test.Legacy('SPELL_DAMAGE',999,'Other',8,999))
          Test.PumpQueue();assert(Equal(Test.State('queued').payload,a)and Test.calls==1)""")

    def test_public_queue_preserves_complete_nil_payload_native_and_legacy(self):
        observations = []
        for native in [True, False]:
            self.setUp()
            self.check("""Test.AddOrdinary('queued','CAPTURED_CLEU');local data=Test.Add('capture','SPELL_DAMAGE')
              data.triggerFunc=function(states,event,...)Test.captured=Pack(...);WeakAuras.ScanEvents('CAPTURED_CLEU',...);return false end
              Input=Test.Legacy('SPELL_DAMAGE',133,'Spell',4,125,nil,false,nil);Test.SetNative(Input)""")
            if not native:
                self.lua.execute("CombatLogGetCurrentEventInfo=nil")
            self.check("""Test.Ingress(Input);assert(Equal(Test.captured,Input));Test.PumpQueue()
              Observed=Test.State('queued').payload;assert(Equal(Observed,Input)and Observed.n==Input.n)""")
            payload = self.lua.globals().Observed
            observations.append([payload['n'], *[payload[i] for i in range(1, 16)]])
        self.assertEqual(observations[0], observations[1])

    def test_queue_arity_fix_removal_fails_runtime_control(self):
        original = Path.read_text

        def mutate(path, *args, **kwargs):
            source = original(path, *args, **kwargs)
            if path.name == 'GenericTrigger.lua':
                self.assertIn('unpack(event.args, 1, event.n)', source)
                source = source.replace('unpack(event.args, 1, event.n)', 'unpack(event.args)')
                source = source.replace('args = {...}, n = select("#", ...)', 'args = {...}')
            return source

        with patch.object(Path, 'read_text', mutate):
            mutated = fixture.adapter_vm(self.engine)
        with self.assertRaisesRegex(Exception, 'queue arity mutation escaped'):
            mutated.execute("""Test.Add('a','SPELL_DAMAGE');local a=Test.Legacy('SPELL_DAMAGE',133,'Spell',4,125,nil,false,nil)
              WeakAuras.ScanEvents('COMBAT_LOG_EVENT_UNFILTERED',unpack(a,1,a.n));Test.PumpQueue()
              local got=Test.State('a').payload;assert(Equal(got,a)and got.n==a.n,'queue arity mutation escaped')""")

    def test_identical_real_callbacks_and_delayed_queue_keep_both_hits(self):
        self.check("""Test.Add('a','SWING_DAMAGE');local a=Test.Legacy('SWING_DAMAGE',125,-1)
          Test.SetNative(a);Test.Ingress(a);Test.Ingress(a);assert(Test.State('a').count==2 and Test.calls==2)
          WeakAuras.ScanEvents('COMBAT_LOG_EVENT_UNFILTERED',unpack(a,1,a.n));Test.PumpQueue()
          assert(Test.State('a').count==3 and Test.calls==2)""")

    def test_range_rechecks_player_GUID_and_visibility_without_flag_writes(self):
        self.check("""C_SwingTimer.IsTargetWithinSwingRange=function()World.player='REPLACED';return true end
          local value,reason=Private.GetWrathTargetRange();assert(value==nil and reason=='TARGET_CHANGED')
          Test.ResetWorld();C_SwingTimer.IsTargetWithinSwingRange=function()World.visible=false;return false end
          value,reason=Private.GetWrathTargetRange();assert(value==nil and reason=='TARGET_CHANGED')""")

    def test_direction_rechecks_player_GUID_after_snapshot(self):
        self.check("""local original=UnitPosition;UnitPosition=function(unit)local a,b,c,d=original(unit);World.player='REPLACED';return a,b,c,d end
          local value,reason=Private.GetWrathTargetDirection();assert(value==nil and reason=='TARGET_CHANGED')""")

    def test_public_readers_never_expose_raw_identity_or_error_text(self):
        self.check("""local value,reason=Private.GetWrathTargetDirection();assert(reason=='OK')
      local allowed={angleDegrees=true,half=true,direction=true,distance2D=true,distanceSquared=true,
        heightDifference=true,sampleTime=true,distance3D=true,playerFacingRadians=true,targetBearingRadians=true}
      local n=0;for key in pairs(value)do n=n+1;assert(allowed[key], 'unexpected public geometry field')end;assert(n==10)
          UnitPosition=function()error('SECRET_GUID_AND_COORDINATES')end
          value,reason=Private.GetWrathTargetDirection();assert(value==nil and reason=='API_ERROR')
          C_SwingTimer.IsTargetWithinSwingRange=function()error('SECRET_RANGE')end
          value,reason=Private.GetWrathTargetRange();assert(value==nil and reason=='API_ERROR')""")


class Lua51(Cases, unittest.TestCase):
    engine = "lua51"


class LuaJIT(Cases, unittest.TestCase):
    engine = "luajit21"


if __name__ == "__main__":
    unittest.main(verbosity=2)
