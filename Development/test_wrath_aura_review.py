"""Independent adversarial tests of actual BuffTrigger2, using its runtime fixture.

No BuffTrigger2 extraction, cache model, native performance or live-client claims.
"""
import argparse
import importlib
import os
from pathlib import Path
import sys
import unittest

import test_wrath_auras as fixture

ROOT = Path(os.environ.get("WA_TEST_ROOT", Path(__file__).resolve().parents[1]))


class ReviewCases:
    engine = None

    def setUp(self):
        self.lua = importlib.import_module("lupa." + self.engine).LuaRuntime(unpack_returned_tuples=True)
        self.lua.execute(fixture.MOCK)

    def load(self, preamble=""):
        self.lua.execute(preamble)
        fixture.load_capabilities(self.lua)
        self.lua.execute((ROOT / "WeakAuras/BuffTrigger2.lua").read_text(encoding="utf-8-sig"),
                         "WeakAuras", self.lua.globals().Private)

    def check(self, code):
        self.lua.execute(code)

    def test_false_instance_lookup_is_malformed_not_a_removal(self):
        self.load()
        self.check("""Add('p');Tick();C_UnitAuras.GetAuraDataByAuraInstanceID=function()return false end
        Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}});Tick()
        assert(Count('p')==1 and First('p').index==1 and not First('p').auraInstanceID)""")

    def test_false_optional_lists_reject_the_whole_delta(self):
        for field in ("addedAuras", "updatedAuraInstanceIDs", "removedAuraInstanceIDs"):
            with self.subTest(field=field):
                self.setUp()
                self.load()
                self.check("""Add('p');Tick();server.A.HELPFUL[1].applications=7
                Emit('UNIT_AURA_DELTA','player',{[""" + repr(field) + """]=false});Tick()
                assert(Count('p')==1 and First('p').stacks==7 and First('p').index==1)""")

    def test_scalar_instance_lookup_rejects_atomically(self):
        for scalar in ("42", "'bad'", "true"):
            with self.subTest(scalar=scalar):
                self.setUp()
                self.load()
                self.check("""Add('p');Tick();C_UnitAuras.GetAuraDataByAuraInstanceID=function()return """ + scalar + """ end
                Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}});Tick()
                assert(Count('p')==1 and First('p').index==1)""")

    def test_nonfinite_native_icon_uses_valid_legacy_icon(self):
        for invalid in ("0/0", "math.huge", "-math.huge"):
            with self.subTest(icon=invalid):
                self.setUp()
                self.load("""C_UnitAuras.GetUnitAuras=function(u,filter)
                if filter=='HELPFUL'then local a=Aura(101);a.icon=""" + invalid + """;return {a}else return {}end end""")
                self.check("Add('p');Tick();assert(First('p').index==1 and First('p').icon=='icon' and not First('p').auraInstanceID)")

    def test_unit_exists_without_guid_cannot_keep_native_state(self):
        self.load()
        self.check("""Add('p');Tick();guids.player=nil
        UnitExists=function(u)return u=='player' or guids[u]~=nil end
        Emit('UNIT_AURA','player');Tick();assert(Count('p')==0)""")

    def test_hidden_alias_falls_back_while_visible_alias_updates(self):
        self.load()
        self.check("""Add('p');Add('t','target');Tick();local old=First('t');local n=nativeReads
        visible.target=false;server.A.HELPFUL[1].applications=3
        Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}});Tick()
        assert(nativeReads==n and First('p').auraInstanceID==101 and First('p').stacks==3)
        assert(First('t').index==1 and not First('t').auraInstanceID and First('t').stacks==3)
        assert(not BuffTrigger.SetToolTip({},old))""")

    def test_rebind_during_id_lookup_cannot_commit_old_guid(self):
        self.load()
        self.check("""Add('p');Add('t','target');Tick();server.B.HELPFUL={Aura(303)}
        server.A.HELPFUL[1].applications=3
        C_UnitAuras.GetAuraDataByAuraInstanceID=function(u,id)guids.target='B';return server.A.HELPFUL[1]end
        Emit('UNIT_AURA_DELTA','target',{updatedAuraInstanceIDs={101}});Tick()
        assert(First('p').stacks==3 and First('p').index==1)
        assert(First('t').GUID=='B' and First('t').auraInstanceID==303)""")

    def test_filter_throw_after_staging_rejects_all_changes(self):
        self.load()
        self.check("""Add('p');Tick();local a=Aura(202);server.A.HELPFUL[2]=a
        C_UnitAuras.IsAuraFilteredOutByInstanceID=function(u,id,f)if f=='HARMFUL'then error('late filter failure')end;return false end
        Emit('UNIT_AURA_DELTA','player',{addedAuras={a},removedAuraInstanceIDs={101}});Tick()
        assert(Count('p')==2);for _,s in pairs(Active('p'))do assert(s.index and not s.auraInstanceID)end""")

    def test_added_borrowed_row_mutation_after_event_cannot_change_snapshot(self):
        self.load()
        self.check("""Add('p');Tick();local a=Aura(202);server.A.HELPFUL[2]=a;local payload={addedAuras={a}}
        Emit('UNIT_AURA_DELTA','player',payload);a.applications=99;a.name='borrowed-mutation';payload.addedAuras={}
        Tick();assert(Count('p')==2);local found=false
        for _,s in pairs(Active('p'))do if s.auraInstanceID==202 then assert(s.stacks==1 and s.name=='Spell139');found=true end end
        assert(found and a.unit==nil and a.filter==nil)""")

    def test_updated_borrowed_row_mutation_after_event_cannot_change_snapshot(self):
        self.load()
        self.check("""Add('p');Tick();server.A.HELPFUL[1].applications=8
        Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}})
        server.A.HELPFUL[1].applications=99;Tick();assert(First('p').stacks==8)""")

    def test_bulk_borrowed_row_mutation_without_notification_does_not_change_cache(self):
        self.load()
        self.check("""Add('p');Tick();server.A.HELPFUL[1].applications=99;Tick()
        assert(First('p').stacks==1 and First('p').auraInstanceID==101)""")

    def test_unloaded_alias_backlinks_ignore_late_events(self):
        self.load()
        self.check("""Add('p');Add('t','target');Tick();BuffTrigger.UnloadDisplays({p=true});local n=updates.p
        server.A.HELPFUL={};Emit('UNIT_AURA_DELTA','player',{removedAuraInstanceIDs={101}})
        Emit('UNIT_AURA_DELTA','target',{removedAuraInstanceIDs={101}});Tick()
        assert(updates.p==n and Count('t')==0)
        BuffTrigger.UnloadAll();n=nativeReads;Emit('UNIT_AURA_DELTA','target',{addedAuras={Aura(303)}});Tick()
        assert(nativeReads==n)""")

    def test_tooltip_clear_throw_uses_legacy_numeric_filter(self):
        self.load("GameTooltip.ClearLines=function()error('clear failure')end")
        self.check("""Add('p','player',{fetchTooltip=true,use_tooltipValue=true,tooltipValueNumber='1',tooltipValue_operator='>=',tooltipValue='5'})
        Tick();assert(First('p') and First('p').index==1 and not First('p').auraInstanceID)""")

    def test_late_old_target_delta_rebinds_before_new_projection(self):
        self.load()
        self.check("""Add('p');Add('t','target');Tick();server.B.HELPFUL={Aura(303)};guids.target='B'
        Emit('UNIT_AURA_DELTA','target',{addedAuras={Aura(999)}});Tick()
        assert(First('t').GUID=='B' and First('t').auraInstanceID==303 and Count('t')==1)
        assert(First('p').auraInstanceID==101 and Count('p')==1)""")


class Lua51AuraReview(ReviewCases, unittest.TestCase):
    engine = "lua51"


class LuaJITAuraReview(ReviewCases, unittest.TestCase):
    engine = "luajit21"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--root")
    args, remaining = parser.parse_known_args()
    if args.root:
        ROOT = Path(args.root).resolve()
    unittest.main(argv=[sys.argv[0]] + remaining)
