-- Run from the repository root with Lua 5.1. No WoW client or user auras needed.
local sourcePath = arg[1] or "WeakAuras/WeakAuras.lua"
local file = assert(io.open(sourcePath, "rb"))
local source = file:read("*a"):gsub("\r\n", "\n")
file:close()

local function section(first, following, content)
  content = content or source
  local start = assert(content:find(first, 1, true), first)
  local finish = assert(content:find(following, start, true), following)
  return content:sub(start, finish - 1)
end

local handler = section("local loadedFrame = CreateFrame", "function Private.SetImporting(")
local gates = section("function Private.SquelchingActions(uid)", "function WeakAuras.InLoadingScreen()")
local regionFile = assert(io.open("WeakAuras/RegionTypes/RegionPrototype.lua", "rb"))
local regionSource = regionFile:read("*a"):gsub("\r\n", "\n")
regionFile:close()
local sound = section("local function SoundPlayHelper(self)", "local function hasSound(options)", regionSource)
local passed = 0
local function test(name, callback)
  local ok, why = pcall(callback)
  assert(ok, name .. ": " .. tostring(why))
  passed = passed + 1
  print("PASS " .. name)
end

local function fixture(limit)
  local clock, frame = 0, nil
  local callbacks, scheduled = {}, {}
  local options, loading, played = false, false, 0
  local saved = {login_squelch_time = limit, lastLoaded = {}}
  local private = {frames = {}}
  local wa = {
    IsLoginFinished = function() return false end,
    IsOptionsOpen = function() return options end,
    InLoadingScreen = function() return loading end,
  }
  private.PostAddCompanion = function() end
  private.InitializeEncounterAndZoneLists = function() end
  private.GetDataByUID = function() return {information = {squelchOnLoad = true}} end
  private.StartProfileSystem = function() end
  private.StopProfileSystem = function() end
  local environment = setmetatable({
    Private = private,
    WeakAuras = wa,
    GetTime = function() return clock end,
    CreateFrame = function()
      frame = {RegisterEvent = function() end}
      frame.SetScript = function(self, key, value) self[key] = value end
      return frame
    end,
    timer = {ScheduleTimer = function(_, callback, delay)
      scheduled[#scheduled + 1] = {at = clock + delay, callback = callback}
    end},
    FixtureDB = saved,
    FixtureCallbacks = callbacks,
    PlaySoundFile = function(path, channel)
      assert(path == "synthetic.ogg" and channel == "Master")
      played = played + 1
      return true, 123
    end,
  }, {__index = _G})
  local setup = "local db=FixtureDB; local loginQueue=FixtureCallbacks; local squelch_actions=true; local inLoadingScreen;\n"
  local chunk = assert(loadstring(setup .. handler .. gates .. "\nreturn function() return squelch_actions end"))
  setfenv(chunk, environment)
  local muted = chunk()
  local soundChunk = assert(loadstring(sound .. "\nreturn SoundPlayHelper"))
  setfenv(soundChunk, environment)
  local play = soundChunk()
  local region = {uid = "synthetic", soundOptions = {sound = "synthetic.ogg"}}
  frame.OnEvent(frame, "PLAYER_ENTERING_WORLD")
  return {
    advance = function(value)
      clock = value
      for i = #scheduled, 1, -1 do
        if scheduled[i].at <= clock then
          local callback = scheduled[i].callback
          table.remove(scheduled, i)
          callback()
        end
      end
    end,
    drain = function() for _, callback in ipairs(callbacks) do callback() end end,
    muted = muted,
    scheduled = scheduled,
    saved = saved,
    private = private,
    options = function(value) options = value end,
    loading = function(value) loading = value end,
    play = function() play(region) end,
    played = function() return played end,
  }
end

test("callback_before_deadline_retains_original_release_time", function()
  local f = fixture(10)
  f.advance(9.999)
  f.drain()
  assert(f.muted() and #f.scheduled == 1 and f.scheduled[1].at == 10)
  f.advance(10)
  assert(not f.muted())
end)

test("callback_at_or_after_deadline_releases_sound_gate", function()
  for _, value in ipairs({10, 10.001, 17.804, 30}) do
    local f = fixture(10)
    f.advance(value)
    f.drain()
    assert(not f.muted() and #f.scheduled == 0)
  end
end)

test("zero_and_nondefault_intervals_retain_their_own_deadlines", function()
  for _, pair in ipairs({{0, 0}, {20, 19.999}, {20, 20}, {20, 21}}) do
    local f = fixture(pair[1])
    f.advance(pair[2])
    f.drain()
    assert(f.muted() == (pair[2] < pair[1]))
    f.advance(math.max(pair[1], pair[2]))
    assert(not f.muted())
  end
end)

test("options_loading_and_per_aura_guards_survive_global_release", function()
  local f = fixture(10)
  f.advance(17.804)
  f.drain()
  f.play()
  assert(f.played() == 1)
  f.options(true)
  f.play()
  assert(f.played() == 1)
  f.options(false)
  f.loading(true)
  f.play()
  assert(f.played() == 1)
  f.loading(false)
  f.saved.lastLoaded.synthetic = 17.804
  assert(f.private.SquelchingActions("synthetic"))
  f.advance(18.303)
  assert(f.private.SquelchingActions("synthetic"))
  f.advance(18.304)
  assert(not f.private.SquelchingActions("synthetic"))
  f.play()
  assert(f.played() == 2)
end)

assert(passed == 4)
print("Passed " .. passed .. " startup regressions")
