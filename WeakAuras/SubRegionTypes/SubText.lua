if not WeakAuras.IsLibsOK() then return end
---@type string
local AddonName = ...
---@class Private
local Private = select(2, ...)

local SharedMedia = LibStub("LibSharedMedia-3.0");
local L = WeakAuras.L;

local screenWidth, screenHeight = math.ceil(GetScreenWidth() / 20) * 20, math.ceil(GetScreenHeight() / 20) * 20

local defaultFont = WeakAuras.defaultFont
local defaultFontSize = WeakAuras.defaultFontSize

local default = function(parentType)
  if parentType == "icon" then
    -- No Shadow, but Outline
    return {
      text_text = "%p",
      text_color = {1, 1, 1, 1},
      text_font = defaultFont,
      text_fontSize = defaultFontSize,
      text_fontType = "OUTLINE",
      text_visible = true,
      text_justify = "CENTER",

      text_selfPoint = "AUTO",
      anchor_point = "CENTER",
      anchorXOffset = 0,
      anchorYOffset = 0,

      text_shadowColor = { 0, 0, 0, 1},
      text_shadowXOffset = 0,
      text_shadowYOffset = 0,
      rotateText = "NONE",

      text_automaticWidth = "Auto",
      text_fixedWidth = 64,
      text_wordWrap = "WordWrap",
    }
  else
    -- With Shadow, without Outline
    return {
      text_text = "%n",
      text_color = {1, 1, 1, 1},
      text_font = defaultFont,
      text_fontSize = defaultFontSize,
      text_fontType = "None",
      text_visible = true,
      text_justify = "CENTER",

      text_selfPoint = "AUTO",
      anchor_point = parentType == "aurabar" and "INNER_RIGHT" or "BOTTOMLEFT",
      anchorXOffset = 0,
      anchorYOffset = 0,

      text_shadowColor = { 0, 0, 0, 1},
      text_shadowXOffset = 1,
      text_shadowYOffset = -1,
      rotateText = "NONE",

      text_automaticWidth = "Auto",
      text_fixedWidth = 64,
      text_wordWrap = "WordWrap",
    }
  end
end

local properties = {
  text_visible = {
    display = L["Visibility"],
    setter = "SetVisible",
    type = "bool",
    defaultProperty = true
  },
  text_text = {
    display = L["Text"],
    setter = "ChangeText",
    type = "string",
    control = "WeakAurasInputWithIndentation"
  },
  text_color = {
    display = L["Color"],
    setter = "Color",
    type = "color",
  },
  text_fontSize = {
    display = L["Font Size"],
    setter = "SetTextHeight",
    type = "number",
    min = 6,
    softMax = 72,
    step = 1,
    default = 12
  },
  text_anchorXOffset = {
    display = L["X-Offset"],
    setter = "SetXOffset",
    type = "number",
    softMin = (-1 * screenWidth),
    softMax = screenWidth,
    bigStep = 10,
  },
  text_anchorYOffset = {
    display = L["Y-Offset"],
    setter = "SetYOffset",
    type = "number",
    softMin = (-1 * screenHeight),
    softMax = screenHeight,
    bigStep = 10,
  },
}

local fontObjectCounter = 0

local function create()
  local region = CreateFrame("Frame", nil, UIParent);

  local text = region:CreateFontString(nil, "OVERLAY");
  region.text = text;

  -- WOW's layout system works best if frames and all their parents are anchored
  -- In this case, it appears that a text doesn't get the right size on the initial
  -- load with a custom font. (Though it works if the font is non-custom or after
  -- a ReloadUI). Just moving the normal AnchorSubRegion to the start of modify was not enough
  -- But anchoring the text to UIParent before re-anchoring it correctly does seem to fix
  -- the issue. Also see #1778
  text:SetPoint("CENTER", UIParent, "CENTER")

  text:SetWordWrap(true)
  text:SetNonSpaceWrap(true)

  local fontObject = CreateFont("WeakAuras-SubText-Font" .. fontObjectCounter)
  fontObjectCounter =  fontObjectCounter + 1
  region.text:SetFontObject(fontObject)
  region.fontObject = fontObject

  return region;
end

local function onAcquire(subRegion)
  subRegion:Show()
end

local function onRelease(subRegion)
  subRegion:Hide()
end

local function phaseStart(m, uid, key)
  local ok, token = pcall(rawget(m, "PhaseStart"), m, uid, key)
  if ok then return token end
end

local function phaseFinish(m, token)
  if token ~= nil then pcall(rawget(m, "PhaseFinish"), m, token) end
end

-- This is an observation of an Update, a visibility change or a sampled
-- tick, not elapsed time. Never wake dormant labels just for profiling.
function Private.LabTextState(m, uid, state, hidden)
  local observe = m and rawget(m, "TextState")
  if type(observe) ~= "function" or type(uid) ~= "string" or uid == "" then return end
  local kind = "unknown"
  if hidden or (state and state.show == false) then
    kind = "hidden"
  elseif state and state.progressType == "timed" and not state.p then
    if state.paused then
      kind = "paused"
    elseif state.duration == 0 and state.expirationTime == 0 then
      kind = "zero"
    elseif type(state.duration) == "number" and state.duration > 0 and state.duration < math.huge
      and type(state.expirationTime) == "number" and state.expirationTime < math.huge
      and state.expirationTime > GetTime() then
      kind = "active"
    end
  end
  pcall(observe, m, uid, kind)
end

-- UpdatedTriggerState binds the actual active trigger to each live state.
-- Its presence in the state list means "shown" even if show is omitted.
-- Never infer a mixed aura's active source from the first trigger.
local function idleProgress(state, triggers, regionType, customText)
  if not state or state.show == false or state.paused or state.p then return false end
  local index = state.triggernum
  local entry = index and triggers[index]
  local source = entry and entry.trigger
  if state.trigger then
    if state.trigger ~= source then return false end
  elseif state.show and #triggers == 1 and (not index or index == 1) then
    source = triggers[1].trigger
  else
    return false
  end
  if not source then return false end
  if source.type == "aura2" then
    -- BuffTrigger2.UpdateStateWithNoMatch produces two shapes, depending
    -- on whether a previously matched state was reused. No time can elapse
    -- in either one. Only the plain %p label sleeps, never a sibling %c.
    return regionType == "icon" and source.unit == "target" and source.matchesShowOn == "showAlways"
      and state.active == false and state.expirationTime == math.huge
      and ((state.progressType == "timed" and state.duration == 0)
        or (state.progressType == nil and state.duration == nil))
  end
  if customText or state.progressType ~= "timed" or state.duration ~= 0 or state.expirationTime ~= 0 then
    return false
  end
  return (regionType == "icon" and source.type == "spell" and source.event == "Cooldown Progress (Spell)"
      and not source.use_trackcharge)
    or (regionType == "aurabar" and source.type == "unit" and source.event == "Death Knight Rune"
      and source.use_rune and source.genericShowOn == "showAlways")
end

local function modify(parent, region, parentData, data, first)
  region:SetParent(parent)
  local text = region.text;
  local fontObject = region.fontObject

  local fontPath = SharedMedia:Fetch("font", data.text_font);
  local fontType = data.text_fontType == "None" and "" or data.text_fontType
  text:SetFont(fontPath, data.text_fontSize, fontType);
  if not text:GetFont() and fontPath then -- workaround font not loading correctly
    fontObject:SetFont(fontPath, data.text_fontSize, fontType)
    text:SetFontObject(fontObject)
  end
  if not text:GetFont() then -- Font invalid, set the font but keep the setting
    text:SetFont(STANDARD_TEXT_FONT, data.text_fontSize, fontType);
  end
  if text:GetFont() then
    text:SetText("") -- SetJustifyH is broken unless the text changes
    text:SetText(WeakAuras.ReplaceRaidMarkerSymbols(data.text_text));
  end

  Private.SetTextHeight(text, data.text_fontSize)

  fontObject:SetShadowColor(unpack(data.text_shadowColor))
  if data.text_fontType == "OUTLINE|SLUG" then
    fontObject:SetShadowOffset(0, 0)
  else
    fontObject:SetShadowOffset(data.text_shadowXOffset, data.text_shadowYOffset)
  end
  fontObject:SetJustifyH(data.text_justify or "CENTER")

  if (data.text_automaticWidth == "Fixed") then
    if (data.text_wordWrap == "WordWrap") then
      text:SetWordWrap(true);
      text:SetNonSpaceWrap(true);
    else
      text:SetWordWrap(false);
      text:SetNonSpaceWrap(false);
    end

    text:SetWidth(data.text_fixedWidth);
    region:SetWidth(data.text_fixedWidth);
    region.width = data.text_fixedWidth;
  else
    text:SetWidth(0);
    text:SetWordWrap(true);
    text:SetNonSpaceWrap(true);
  end

  if first then
    local containsCustomText = false
    for index, subRegion in ipairs(parentData.subRegions) do
      if subRegion.type == "subtext" and Private.ContainsCustomPlaceHolder(subRegion.text_text) then
        containsCustomText = true
        break
      end
    end
    if not containsCustomText then
      if type(parentData.conditions) == "table" then
        for _, condition in ipairs(parentData.conditions) do
          if type(condition.changes) == "table" then
            for _, change in ipairs(condition.changes) do
              if type(change.property) == "string"
                and change.property:match("sub%.%d+%.text_text")
              then
                containsCustomText = true
                break
              end
            end
          end
        end
      end
    end
    if containsCustomText and parentData.customText and parentData.customText ~= "" then
      parent.customTextFunc = WeakAuras.LoadFunction("return "..parentData.customText, parentData.id)
      parent.values.customTextUpdateThrottle = parentData.customTextUpdateThrottle or 0
    else
      parent.customTextFunc = nil
      parent.values.customTextUpdateThrottle = 0
    end
    parent.values.custom = nil
    parent.values.lastCustomTextUpdate = nil
    parent.values.customTextUpdated = false
  end

  local texts = {}
  local textStr = data.text_text or ""
  if textStr ~= "" then
    tinsert(texts, textStr)
  end

  local subRegionIndex = 1
  for index, subRegion in ipairs(parentData.subRegions) do
    if subRegion == data then
      subRegionIndex = index
      break;
    end
  end
  if type(parentData.conditions) == "table" then
    local conditionName = "sub."..subRegionIndex..".text_text"
    for _, condition in ipairs(parentData.conditions) do
      if type(condition.changes) == "table" then
        for _, change in ipairs(condition.changes) do
          if type(change.property) == "string" and change.property == conditionName then
            if type(change.value ) == "string" and change.value ~= "" then
              tinsert(texts, change.value)
            end
          end
        end
      end
    end
  end

  local getter = function(key, default)
    local fullKey = "text_text_format_" .. key
    if (data[fullKey] == nil) then
      data[fullKey] = default
    end
    return data[fullKey]
  end

  region.subTextFormatters, region.everyFrameFormatters = Private.CreateFormatters(texts, getter, false, parentData)

  function region:ConfigureTextUpdate()
    local UpdateText
    if region.text_text and Private.ContainsAnyPlaceHolders(region.text_text) then
      local lastValue, lastSecond, lastFormatted
      local lastState, lastExpiration, lastDuration, lastStacks, lastRate, lastPaused
      -- Compile only a single progress placeholder. Qualified rune timers
      -- must read their own trigger, including after a states-table swap.
      local template = region.text_text
      local index = template:match("^%%(%d+)%.p$")
      local trigger = index and tonumber(index)
      local symbol = trigger and template:sub(2) or (template == "%p" and "p")
      local progress = symbol and self.subTextFormatters and self.subTextFormatters[symbol]
      local whole = progress and Private.wholeSecondProgressFormatters
        and Private.wholeSecondProgressFormatters[progress]
      local threshold = whole and whole.threshold
      local round = whole and whole.round
      local replace = Private.ReplacePlaceHolders
      local triggers = whole and template == "%p" and parentData.triggers
      UpdateText = function(frameTick)
        local tick = frameTick == true
        local m = tick and Private.LabProfileMeter and Private.LabProfileMeter()
        local phase = m and rawget(m, "phaseSample") == true and type(parentData.uid) == "string"
          and type(rawget(m, "PhaseStart")) == "function" and type(rawget(m, "PhaseFinish")) == "function"
        local state = parent.state
        if trigger then state = parent.states and parent.states[trigger] end
        if whole and (not tick or (m and rawget(m, "phaseSample") == true)) then
          local observer = m or (Private.LabProfileMeter and Private.LabProfileMeter())
          if observer then Private.LabTextState(observer, parentData.uid, state) end
        end
        local token = phase and phaseStart(m, parentData.uid, "format")
        local textStr = region.text_text or ""
        local reused = false
        local numeric = tick and round and textStr == template and self.subTextFormatters
          and self.subTextFormatters[symbol] == progress
          and Private.ReplacePlaceHolders == replace and state and state.show ~= false
          and state.progressType == "timed" and not state.p
        if numeric then
          -- Always query the actual progress getter. Pause, refresh, speed,
          -- expiry and trigger switches must affect this very tick.
          local value = Private.dynamic_texts.p.get(state)
          -- Use a different key for 60 ("60") and 60.x ("1:00") in
          -- floor mode. Decimal and time-point formats never use this cache.
          local second = type(value) == "number" and value > 0 and value <= 86400
            and value >= threshold and round(value)
          -- Keep the short timer's existing pure integer lookup. Every
          -- Update resets it, even if the formatted integer did not change.
          -- For minute formatting, also guard in-place changes before Update.
          if second and value > 60 then second = -second end
          if value == nil or value == math.huge or value == 0 then
            -- Stock non-timepoint timers always clear on these values. Keep
            -- reading progress, text and anchor on every tick for recovery.
            textStr, lastSecond, lastState = "", nil, nil
          elseif second and second == lastSecond and (second >= 0 or (state == lastState
            and lastExpiration == state.expirationTime and lastDuration == state.duration
            and lastRate == state.modRate and lastStacks == state.stacks and lastPaused == state.paused)) then
            textStr, reused = lastFormatted, true
          else
            textStr = progress(value, state, trigger or state.triggernum)
            lastSecond, lastFormatted = second, textStr
            if second and second < 0 then
              lastState, lastExpiration, lastDuration = state, state.expirationTime, state.duration
              lastStacks, lastRate, lastPaused = state.stacks, state.modRate, state.paused
            end
          end
        else
          textStr = Private.ReplacePlaceHolders(textStr, parent, nil, false, self.subTextFormatters)
          lastSecond, lastState = nil, nil
        end
        local font = text:GetFont()
        -- Stock formats 0 and 99 produce a number, minutes:seconds or
        -- empty text. Even fractional timers cannot contain raid markers.
        -- Custom handlers and all other templates retain full expansion.
        local value = font and (numeric and WeakAuras.ReplaceRaidMarkerSymbols == Private.stockRaidMarkerSymbols
          and textStr or WeakAuras.ReplaceRaidMarkerSymbols(textStr))
        if phase then phaseFinish(m, token) end
        if reused and m then Private.LabCount(m, "text_format_reuse") end
        if font then
          local reuse = tick and value == lastValue and type(value) == "string" and text.GetText
          if reuse then
            if phase then token = phaseStart(m, parentData.uid, "get") end
            local live = text:GetText()
            -- A cleared FontString can read back as nil. Still repair any
            -- non-empty external edit and always write the first clear.
            reuse = live == value or (live == nil and value == "")
            if phase then phaseFinish(m, token) end
          end
          if not reuse then
            if phase then token = phaseStart(m, parentData.uid, "set") end
            text:SetText(value)
            if phase then phaseFinish(m, token) end
          end
          lastValue = value
          if m then Private.LabCount(m, reuse and "text_reuse" or "text_write") end
        end
        if phase then token = phaseStart(m, parentData.uid, "anchor") end
        local anchored = region:Anchor(tick)
        if phase then phaseFinish(m, token) end
        if m and anchored then Private.LabCount(m, "text_anchor_reuse") end
        -- Keep Update subscribed to wake the label synchronously on the
        -- next state change, even after a source switch or clone reuse.
        if not tick and triggers and region.FrameTick and region:IsShown() then
          local idle = value == "" and region.text_text == template
            and self.subTextFormatters and self.subTextFormatters.p == progress
            and Private.ReplacePlaceHolders == replace
            and WeakAuras.ReplaceRaidMarkerSymbols == Private.stockRaidMarkerSymbols
            and idleProgress(state, triggers, parentData.regionType, parent.customTextFunc)
          if idle then
            parent.subRegionEvents:RemoveSubscriber("FrameTick", region)
          else
            parent.subRegionEvents:AddSubscriber("FrameTick", region)
          end
        end
      end
    end

    local Update
    if parent.customTextFunc and UpdateText then
      Update = function()
        if not parent.values.customTextUpdated then
          parent.values.custom = Private.RunCustomTextFunc(parent, parent.customTextFunc)
          parent.values.lastCustomTextUpdate = GetTime()
          parent.values.customTextUpdated = true
        end
        UpdateText()
      end
    else
      Update = UpdateText
    end

    local FrameTick
    if Private.ContainsPlaceHolders(region.text_text, "p")
       or Private.AnyEveryFrameFormatters(region.text_text, region.everyFrameFormatters)
    then
      FrameTick = UpdateText and function() UpdateText(true) end
    end

    if parent.customTextFunc and parentData.customTextUpdate == "update" then
      if Private.ContainsCustomPlaceHolder(region.text_text) then
        FrameTick = function()
          if not parent.values.lastCustomTextUpdate
          or parent.values.lastCustomTextUpdate + parent.values.customTextUpdateThrottle < GetTime()
          then
            parent.values.custom = Private.RunCustomTextFunc(parent, parent.customTextFunc)
            parent.values.lastCustomTextUpdate = GetTime()
            parent.values.customTextUpdated = true
          end
          UpdateText(true)
        end
      end
    end

    region.Update = Update
    region.FrameTick = FrameTick

    if not UpdateText then
      if text:GetFont() then
        local textStr = region.text_text
        textStr = textStr:gsub("\\n", "\n");
        text:SetText(WeakAuras.ReplaceRaidMarkerSymbols(textStr))
      end
    end
  end

  function region:ConfigureSubscribers()
    local visible = self:IsShown()
    if not visible and self.FrameTick and Private.LabProfileMeter then
      local m = Private.LabProfileMeter()
      if m and type(self.text_text) == "string" and (self.text_text == "%p" or self.text_text:match("^%%%d+%.p$")) then
        Private.LabTextState(m, parentData.uid, nil, true)
      end
    end
    -- Conditions can alternate two labels (e.g. cooldown and rune grace).
    -- Drop the previous label's subscriptions when it becomes hidden.
    -- The immediate Update below refreshes it when shown again.
    if visible and self.Update then
      parent.subRegionEvents:AddSubscriber("Update", region)
    else
      parent.subRegionEvents:RemoveSubscriber("Update", region)
    end
    if visible and self.FrameTick then
      parent.subRegionEvents:AddSubscriber("FrameTick", region)
    else
      parent.subRegionEvents:RemoveSubscriber("FrameTick", region)
    end
    if self.Update and parent.state and visible then
      self:Update()
    end
  end

  function region:ChangeText(msg)
    region.text_text = msg
    region:ConfigureTextUpdate()
    region:ConfigureSubscribers()
  end

  region.text_text = data.text_text
  region:ConfigureTextUpdate()

  function region:SetTextHeight(size)
    local fontPath = SharedMedia:Fetch("font", data.text_font);
    if not text:GetFont() then -- Font invalid, set the font but keep the setting
      text:SetFont(STANDARD_TEXT_FONT, size, fontType);
    else
      region.text:SetFont(fontPath, size, fontType);
    end
    Private.SetTextHeight(region.text, size)
    region:Anchor();
  end

  function region:SetVisible(visible)
    if visible then
      self:Show()
    else
      self:Hide()
    end
    region:ConfigureSubscribers()
  end

  function region:Color(r, g, b, a)
    region.color_r = r;
    region.color_g = g;
    region.color_b = b;
    region.color_a = a;
    if (r or g or b) then
      a = a or 1;
    end
    text:SetTextColor(region.color_anim_r or r, region.color_anim_g or g,
                      region.color_anim_b or b, region.color_anim_a or a)
  end

  local selfPoint = data.text_selfPoint
  if selfPoint == "AUTO" then
    if parentData.regionType == "icon" then
      local anchorPoint = data.anchor_point or "CENTER"
      if anchorPoint:sub(1, 6) == "INNER_" then
        selfPoint = anchorPoint:sub(7)
      elseif anchorPoint:sub(1, 6) == "OUTER_" then
        anchorPoint = anchorPoint:sub(7)
        selfPoint = Private.inverse_point_types[anchorPoint] or "CENTER"
      else
        selfPoint = "CENTER"
      end
    elseif parentData.regionType == "aurabar" then
      selfPoint = data.anchor_point or "CENTER"
      if selfPoint:sub(1, 5) == "ICON_" then
        selfPoint = selfPoint:sub(6)
      elseif selfPoint:sub(1, 6) == "INNER_" then
        selfPoint = selfPoint:sub(7)
      end
      selfPoint = Private.point_types[selfPoint] and selfPoint or "CENTER"
    else
      selfPoint = Private.inverse_point_types[data.anchor_point or "CENTER"] or "CENTER"
    end
  end

  region.text_anchorXOffset = data.text_anchorXOffset
  region.text_anchorYOffset = data.text_anchorYOffset

  region.Anchor = function(self, tick)
    local x, y = self.text_anchorXOffset or 0, self.text_anchorYOffset or 0
    -- Resolve only stock point anchors. Read the actual relative frame
    -- every time to catch recycled regions and outside layout changes.
    if tick == true and text.GetNumPoints and text.GetPoint and Private.point_types[selfPoint] then
      local target
      local point = data.anchor_point or "CENTER"
      if Private.aurabarAnchor and parent.AnchorSubRegion == Private.aurabarAnchor then
        target = parent.bar
        if point == "INNER_CENTER" then
          point = "CENTER"
        elseif not Private.point_types[point] then
          if point:sub(1, 6) == "INNER_" then
            point = point:sub(7)
            if point:find("LEFT", 1, true) then x = x + 2
            elseif point:find("RIGHT", 1, true) then x = x - 2 end
            if point:find("TOP", 1, true) then y = y - 2
            elseif point:find("BOTTOM", 1, true) then y = y + 2 end
          elseif point:sub(1, 5) == "ICON_" then
            target, point = parent.icon, point:sub(6)
          end
        end
      elseif Private.iconAnchor and parent.AnchorSubRegion == Private.iconAnchor then
        target = parent.icon
        if not Private.point_types[point] then
          -- A missing inner/outer frame must still be created by the original.
          if point:sub(1, 6) == "INNER_" then
            target, point = parent.inner, point:sub(7)
          elseif point:sub(1, 6) == "OUTER_" then
            target, point = parent.outer, point:sub(7)
          end
        end
      end
      if target and Private.point_types[point] and text:GetNumPoints() == 1 then
        local own, relative, actual, dx, dy = text:GetPoint(1)
        if own == selfPoint and relative == target and actual == point and dx == x and dy == y then
          return true
        end
      end
    end
    parent:AnchorSubRegion(text, "point", data.anchor_point, selfPoint, self.text_anchorXOffset or 0, self.text_anchorYOffset or 0)
  end

  region.SetXOffset = function(self, xOffset)
    if self.text_anchorXOffset == xOffset then
      return
    end
    self.text_anchorXOffset = xOffset
    self:Anchor()
  end

  region.SetYOffset = function(self, yOffset)
    if self.text_anchorYOffset == yOffset then
      return
    end
    self.text_anchorYOffset = yOffset
    self:Anchor()
  end

  region:Color(data.text_color[1], data.text_color[2], data.text_color[3], data.text_color[4]);
  region:SetVisible(data.text_visible)
end

local function addDefaultsForNewAura(data)
  if data.regionType == "aurabar" then
    tinsert(data.subRegions, {
      ["type"] = "subtext",
      text_text = "%p",
      text_color = {1, 1, 1, 1},
      text_font = defaultFont,
      text_fontSize = defaultFontSize,
      text_fontType = "None",
      text_justify = "CENTER",
      text_visible = true,

      text_selfPoint = "AUTO",
      anchor_point = "INNER_LEFT",
      anchorXOffset = 0,
      anchorYOffset = 0,

      text_shadowColor = { 0, 0, 0, 1},
      text_shadowXOffset = 1,
      text_shadowYOffset = -1,

      rotateText = "NONE",
    });

    tinsert(data.subRegions, {
      ["type"] = "subtext",
      text_text = "%n",
      text_color = {1, 1, 1, 1},
      text_font = defaultFont,
      text_fontSize = defaultFontSize,
      text_fontType = "None",
      text_justify = "CENTER",
      text_visible = true,

      text_selfPoint = "AUTO",
      anchor_point = "INNER_RIGHT",
      anchorXOffset = 0,
      anchorYOffset = 0,

      text_shadowColor = { 0, 0, 0, 1},
      text_shadowXOffset = 1,
      text_shadowYOffset = -1,

      rotateText = "NONE",
    });
  elseif data.regionType == "icon" then
    tinsert(data.subRegions, {
      ["type"] = "subtext",
      text_text = "%s",
      text_color = {1, 1, 1, 1},
      text_font = defaultFont,
      text_fontSize = defaultFontSize,
      text_fontType = "OUTLINE",
      text_justify = "CENTER",
      text_visible = true,

      text_selfPoint = "AUTO",
      anchor_point = "INNER_BOTTOMRIGHT",
      anchorXOffset = 0,
      anchorYOffset = 0,

      text_shadowColor = { 0, 0, 0, 1},
      text_shadowXOffset = 0,
      text_shadowYOffset = 0,

      rotateText = "NONE",
    });
  end
end

local function supports(regionType)
  return regionType == "texture"
         or regionType == "progresstexture"
         or regionType == "icon"
         or regionType == "aurabar"
         or regionType == "empty"
end

WeakAuras.RegisterSubRegionType("subtext", L["Text"], supports, create, modify, onAcquire, onRelease,
                                default, addDefaultsForNewAura, properties)
