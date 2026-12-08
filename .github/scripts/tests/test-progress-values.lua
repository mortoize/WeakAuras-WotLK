-- Explicit collection is a standalone test operation, never a game policy.
local sourcePath = arg[1] or "WeakAuras/WeakAuras.lua"
local file = assert(io.open(sourcePath, "rb"))
local source = file:read("*a")
file:close()
local first = assert(source:find("-- ProgressSource values", 1, true))
local following = assert(source:find("function Private.GetProgressSourcesForUi", first, true))
local interner = source:sub(first, following - 1)
local passed = 0
local function test(name, callback)
  local environment = setmetatable({Private = {}, tinsert = table.insert}, {__index = _G})
  local chunk = assert(loadstring(interner))
  setfenv(chunk, environment)
  chunk()
  local ok, why = pcall(callback, environment.Private.GetProgressValueConstant)
  assert(ok, name .. ": " .. tostring(why))
  passed = passed + 1
  print("PASS " .. name)
end

test("unused_progress_constants_are_collectable", function(intern)
  local watched = setmetatable({}, {__mode = "v"})
  for i = 1, 1000 do watched[i] = intern({i, "synthetic"}) end
  collectgarbage("collect")
  collectgarbage("collect")
  assert(next(watched) == nil)
end)

test("live_dropdown_keys_keep_canonical_identity", function(intern)
  local value = intern({3, "duration"})
  local choices = {[value] = "Duration"}
  value = nil
  collectgarbage("collect")
  assert(choices[intern({3, "duration"})] == "Duration")
  local duration = intern({3, "duration"})
  local expiration = intern({3, "expirationTime"})
  assert(duration ~= expiration)
end)

test("auto_manual_subelement_and_nil_keep_comparison_semantics", function(intern)
  assert(intern(nil) == nil)
  local auto = intern({-1, "a"})
  local manual = intern({0, "a", 5, 10})
  assert(auto == intern({-1, "other"}))
  assert(manual == intern({0, "other", 20, 30}))
  assert(auto ~= manual and manual[3] == 5 and manual[4] == 10)
  local sub = intern({-2, "a"})
  assert(sub ~= intern({-2, "other"}) and sub == intern({-2, "a"}))
end)

test("sparse_pool_churn_preserves_held_values", function(intern)
  local held = {}
  for i = 1, 200 do held[i] = intern({i, "property"}) end
  for i = 1, 200, 2 do held[i] = nil end
  for _ = 1, 8 do
    collectgarbage("collect")
    for i = 1, 200 do
      local value = intern({i, "property"})
      if held[i] then assert(held[i] == value) else held[i] = value end
    end
    for i = 1, 200, 2 do held[i] = nil end
  end
end)

assert(passed == 4)
print("Passed " .. passed .. " progress value regressions")
