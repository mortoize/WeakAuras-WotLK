-- Actual TSU/descriptor/compiler composition; authored data only.
local root = arg[1] or "."
local optimized = true
local file = assert(io.open(root .. "/.github/scripts/tests/test-custom-variable-metadata.lua", "rb"))
local source = file:read("*a"):gsub("\r\n", "\n")
file:close()
local boundary = assert(source:find("\nlocal passed = 0", 1, true))
local prepare, compile, run = assert(loadstring(source:sub(1, boundary - 1)
  .. "\nreturn prepare, compile, run"))()
local passed = 0
local function test(name, callback)
  local ok, why = pcall(callback)
  assert(ok, name .. ": " .. tostring(why))
  passed = passed + 1
  print("PASS " .. name)
end
test("runtime_keeps_metadata_but_avoids_only_unused_choice_interning", function()
  for _, kind in ipairs({"Icon", "AuraBar", "ProgressTexture", "StopMotion"}) do
    local e = prepare(kind, true)
    e.InternCalls = 0
    local intern = e.Private.GetProgressValueConstant
    e.Private.GetProgressValueConstant = function(value)
      e.InternCalls = e.InternCalls + 1
      return intern(value)
    end
    compile(e)
    assert(e.Calls == 2 and e.Region.alpha == .5)
    assert(e.InternCalls == (optimized and 0 or 3))
    local first = e.Private.GetProperties(e.Data).progressSource.values
    local second = e.Private.GetProperties(e.Data).progressSource.values
    local seen, count = {}, 0
    for key, label in pairs(first) do
      count = count + 1
      assert(second[key], "held UI keys must retain canonical identity")
      if key[1] == 1 then
        assert(key[2] == "probe" and label[1] == "Trigger 1" and label[2] == "Probe")
      else
        seen[key[1]] = label
      end
    end
    assert(count == 3 and seen[-1] == "Automatic" and seen[0] == "Manual")
  end
end)
test("reentrant_ui_from_actual_custom_metadata_still_builds_complete_choices", function()
  for _, kind in ipairs({"Icon", "AuraBar", "ProgressTexture", "StopMotion"}) do
    local e = prepare(kind, false)
    run([[
      local original = Events.aura[1].tsuConditionVariables
      local entered = false
      ReentrantUi = 0
      Events.aura[1].tsuConditionVariables = function()
        if not entered then
          entered = true
          local choices = Private.GetProperties(Data).progressSource.values
          local count = 0
          for _ in pairs(choices) do count = count + 1 end
          assert(count == 3)
          ReentrantUi = ReentrantUi + 1
          entered = false
        end
        return original()
      end
    ]], e)
    compile(e)
    assert(e.Calls == 4 and e.ReentrantUi == 2 and e.Region.alpha == .5)
  end
end)
assert(passed == 2)
print("Passed " .. passed .. " actual UI work regressions")
