"""Compile actual prototypes and execute through the actual built-in WA sandbox.

The reported Soulstone import preview failed at execution, not Lua compilation.
No synthetic ExecEnv alias is installed. WoW metadata/cooldown APIs are modeled;
native game/render/performance acceptance is not established here.
"""
import importlib
import os
from pathlib import Path
import unittest

ROOT = Path(os.environ.get("WA_TEST_ROOT", Path(__file__).resolve().parents[1]))


def section(path, start, end):
    source = (ROOT / path).read_text("utf-8-sig")
    offset = source.index(start)
    return source[offset:source.index(end, offset)]


def load_builtin_loader(vm):
    """Keep the real sandbox's PrivateForBuiltIn lookup and function cache."""
    vm.execute("""
    mixins = {}; blockedFunctions = {}; blockedTables = {}; overridden = {}
    exec_env_custom = {}
    function CopyTable(t)
      local r = {}; for k, v in pairs(t) do r[k] = v end; return r
    end
    """)
    vm.execute(section("WeakAuras/AuraEnvironment.lua",
                       "local PrivateForBuiltIn = {",
                       "\nfunction Private.GetSanitizedGlobal"))


def machine(engine):
    vm = importlib.import_module("lupa." + engine).LuaRuntime(unpack_returned_tuples=True)
    vm.execute(r'''
    Private = {ExecEnv = {}}
    WeakAuras = {newFeatureString = ""}
    L = setmetatable({}, {__index = function(_, k) return k end})
    legacyItems = 0; nativeItems = 0; legacyIcons = 0; nativeIcons = 0
    itemName = "Soulstone"; itemLink = "item:36895:0"; itemMiss = false
    start = 10; duration = 1800; enabled = 1; gcd = false; now = 15
    function ItemResult()
      if not itemMiss then
        return itemName, itemLink, 1, 80, 70, "Consumable", "Other", 1, "", "item-icon", 0
      end
    end
    function GetItemInfo(item) legacyItems = legacyItems + 1; return ItemResult() end
    function GetSpellInfo(id)
      legacyIcons = legacyIcons + 1; return "Spell", "Rank", "legacy-spell-icon"
    end
    function GetItemIcon(item) return "item-icon" end
    function GetItemCount(item, bank, charges)
      lastCountArgs = {item, bank, charges}; return 3
    end
    function GetTime() return now end
    function WeakAuras.GetItemCooldown(item, showgcd)
      lastCooldownArgs = {item, showgcd}; return start, duration, enabled, gcd
    end
    function Private.ExecEnv.ScheduleScan(time, event) scheduled = {time, event} end
    function Private.ExecEnv.ParseStringCheck()
      return {Check = function() return true end}
    end
    function Private.ExecEnv.CreateSpellChecker()
      return {AddExact = function() end, AddName = function() end, Check = function() return true end}
    end
    function NativeItems()
      C_Item = {GetItemInfo = function()
        nativeItems = nativeItems + 1; return ItemResult()
      end}
    end
    function NativeIcons()
      C_Spell = {GetSpellTexture = function()
        nativeIcons = nativeIcons + 1; return "native-spell-icon", "second-icon"
      end}
    end
    ''')
    vm.eval("function(s) assert(loadstring(s))('WeakAuras', Private) end")(
        (ROOT / "WeakAuras/WrathCompat.lua").read_text("utf-8-sig"))
    vm.execute(section("WeakAuras/Prototypes.lua",
                       "Private.ExecEnv.GetItemInfo11 =", "\nlocal GetShapeshiftFormInfo"))
    prototype_sections = [
        ("Combat Log", "Cooldown Progress (Spell)"),
        ("Cooldown Progress (Item)", "Cooldown Progress (Equipment Slot)"),
        ("Cooldown Ready (Item)", "Cooldown Ready (Equipment Slot)"),
        ("Item Count", "Stance/Form/Aura"),
    ]
    vm.execute("Prototypes = {" + "\n".join(
        section("WeakAuras/Prototypes.lua", '  ["' + name + '"] = {',
                '  ["' + following + '"] = {')
        for name, following in prototype_sections) + "}")
    vm.execute("local tinsert, tconcat = table.insert, table.concat\n" +
               section("WeakAuras/GenericTrigger.lua", "function TestForTriState(",
                       "\nfunction Private.EndEvent("))
    load_builtin_loader(vm)
    vm.execute(r'''
    function Build(name, trigger)
      assert(ExecEnv == nil, "Harness must not manufacture an ExecEnv alias")
      local code = ConstructFunction(Prototypes[name], trigger)
      local f = assert(Private.LoadFunction(code, "trigger-environment-regression"))
      assert(getfenv(f).Private.ExecEnv == Private.ExecEnv)
      assert(getfenv(f).Private.GetItemInfo11 == nil, "Private sandbox must stay narrow")
      return f
    end
    function ItemTrigger(extra)
      local t = {type = "item", itemName = 36895, use_itemName = true,
                 genericShowOn = "showAlways", use_genericShowOn = true}
      for k, v in pairs(extra or {}) do t[k] = v end; return t
    end
    function RunItem(name, extra, event, eventItem)
      local state = {}
      local shown = Build(name, ItemTrigger(extra))(state, event or "OPTIONS", eventItem or 36895)
      return state, shown
    end
    function RunCombat(prefix, spellId)
      local trigger = {type = "combatlog", subeventPrefix = prefix, subeventSuffix = "_DAMAGE"}
      local states = {}
      local count = {GetNext = function() return 1 end}
      local ok = Build("Combat Log", trigger)(states, count, "COMBAT_LOG_EVENT_UNFILTERED",
        100, prefix .. "_DAMAGE", "P", "Player", 0, "T", "Target", 0,
        spellId or 12, "Spell", 4, 50)
      assert(ok and states[""])
      return states[""]
    end
    ''')
    return vm


class Cases:
    engine = None

    def setUp(self):
        self.vm = machine(self.engine)

    def check(self, code):
        self.vm.execute(code)

    def test_soulstone_options_preview_legacy_and_native(self):
        for native in (False, True):
            with self.subTest(native=native):
                self.setUp()
                self.check(("NativeItems(); " if native else "") + """
                local s, shown = RunItem("Cooldown Progress (Item)")
                assert(shown and s.itemId == 36895 and s.name == "Soulstone")
                assert(s.itemname == 36895 and s.icon == "item-icon")
                assert(s.duration == 1800 and s.expirationTime == 1810)
                assert(s.progressType == "timed" and s.enabled == 1)
                """)
                self.assertEqual(self.vm.globals().legacyItems, 0 if native else 1)
                self.assertEqual(self.vm.globals().nativeItems, 1 if native else 0)

    def test_item_cooldown_live_event_readiness_and_remaining_schedule(self):
        self.check("""
        NativeItems()
        local s, shown = RunItem("Cooldown Progress (Item)",
          {genericShowOn = "showOnCooldown", use_remaining = true, remaining = "5", remaining_operator = "<="},
          "ITEM_COOLDOWN_STARTED:36895")
        assert(not shown and scheduled[1] == 1805 and scheduled[2] == "COOLDOWN_REMAINING_CHECK:36895")
        now = 1806
        local _, nearEnd = RunItem("Cooldown Progress (Item)",
          {genericShowOn = "showOnCooldown", use_remaining = true, remaining = "5", remaining_operator = "<="},
          "COOLDOWN_REMAINING_CHECK:36895")
        assert(nearEnd)
        local _, ready = RunItem("Cooldown Progress (Item)", {genericShowOn = "showOnReady"})
        assert(not ready)
        start = 0; duration = 0
        local _, readyNow = RunItem("Cooldown Progress (Item)", {genericShowOn = "showOnReady"})
        assert(readyNow)
        """)

    def test_ready_event_compiles_and_preserves_metadata(self):
        self.check("""
        for _,native in ipairs({false, true}) do
          C_Item = nil; if native then NativeItems() end
          local s, shown = RunItem("Cooldown Ready (Item)", nil, "ITEM_COOLDOWN_READY:36895")
          assert(shown and s.itemId == 36895 and s.name == "Soulstone" and s.icon == "item-icon")
        end
        """)

    def test_count_exact_and_name_modes_preserve_bank_and_charges(self):
        self.check("""
        NativeItems()
        local s, shown = RunItem("Item Count", {use_includeBank = true, use_includeCharges = true})
        assert(shown and s.stacks == 3 and s.value == 3 and s.itemId == 36895)
        assert(lastCountArgs[1] == "Soulstone" and lastCountArgs[2] and lastCountArgs[3])
        s = RunItem("Item Count", {use_exact_itemName = true})
        assert(s.stacks == 3 and s.value == 3 and lastCountArgs[1] == 36895)
        assert(lastCountArgs[2] == nil and lastCountArgs[3] == nil)
        """)

    def test_string_item_resolves_link_id_and_preserves_name(self):
        self.check("""
        itemName = 'Soulstone'
        for _,name in ipairs({"Cooldown Progress (Item)", "Cooldown Ready (Item)", "Item Count"}) do
          local t = ItemTrigger({itemName = itemName})
          local s = {}; assert(Build(name, t)(s, "OPTIONS", itemName))
          assert(s.itemId == 36895)
        end
        """)

    def test_native_cache_miss_does_not_duplicate_legacy_request(self):
        self.check("""
        NativeItems(); itemMiss = true
        for _,name in ipairs({"Cooldown Progress (Item)", "Cooldown Ready (Item)", "Item Count"}) do
          local s, shown = RunItem(name)
          assert(shown and s.itemId == 36895)
          if name ~= "Item Count" then assert(s.name == "Invalid") end
        end
        assert(nativeItems == 4 and legacyItems == 0)
        """)

    def test_partial_fault_and_late_native_recovery_in_actual_triggers(self):
        self.check("""
        for _,name in ipairs({"Cooldown Progress (Item)", "Cooldown Ready (Item)", "Item Count"}) do
          for _,bad in ipairs({function() error("fault") end, function() return false end,
                               function() return "partial" end}) do
            C_Item = {GetItemInfo = bad}
            local before = legacyItems; local s, shown = RunItem(name)
            local reads = name == "Item Count" and 2 or 1
            assert(shown and s.itemId == 36895 and legacyItems == before + reads)
          end
          NativeItems(); local before = legacyItems; RunItem(name)
          assert(legacyItems == before)
          C_Item = nil; RunItem(name)
          assert(legacyItems == before + (name == "Item Count" and 2 or 1))
        end
        """)

    def test_combat_log_spell_icon_legacy_native_and_partial(self):
        self.check("""
        local s = RunCombat("SPELL", 133)
        assert(s.icon == "legacy-spell-icon" and s.spellId == 133)
        NativeIcons(); s = RunCombat("SPELL", 133)
        assert(s.icon == "native-spell-icon" and nativeIcons == 1)
        C_Spell.GetSpellTexture = function() error("fault") end
        s = RunCombat("SPELL", 133); assert(s.icon == "legacy-spell-icon")
        C_Spell = nil; s = RunCombat("SPELL", 133); assert(s.icon == "legacy-spell-icon")
        """)

    def test_combat_log_swing_without_spell_uses_question_mark(self):
        self.check(r'''
        NativeIcons()
        local s = RunCombat("SWING")
        assert(s.icon == "Interface\\Icons\\INV_Misc_QuestionMark")
        assert(nativeIcons == 0 and legacyIcons == 0)
        ''')

    def test_foreign_global_execenv_is_never_used_or_overwritten(self):
        self.check("""
        local foreign = setmetatable({}, {__index = function() error("foreign ExecEnv read") end})
        ExecEnv = foreign
        local f = assert(Private.LoadFunction(ConstructFunction(
          Prototypes["Cooldown Progress (Item)"], ItemTrigger()), "foreign-alias"))
        local s = {}; assert(f(s, "OPTIONS") and s.itemId == 36895)
        assert(ExecEnv == foreign); ExecEnv = nil
        """)


for _engine in ("lua51", "luajit21"):
    globals()["TestGeneratedEnvironment_" + _engine] = type(
        "TestGeneratedEnvironment_" + _engine, (Cases, unittest.TestCase), {"engine": _engine})

if __name__ == "__main__":
    unittest.main()
