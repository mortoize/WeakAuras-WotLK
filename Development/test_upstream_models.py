"""Execute real model configuration functions and their delayed callbacks.

Verifies the upstream z,x,y native SetPosition ABI in all four changed files.
Only UI services are modeled; functions are selected verbatim from runtime.
"""
import argparse
import importlib
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(os.environ.get("WA_TEST_ROOT", Path(__file__).resolve().parents[1]))
MOCK = r'''
rad=math.rad
function nop()end
WeakAuras={SetModel=nop,Add=nop,UpdateThumbnail=nop}
Private={barmodels={},StartProfileSystem=nop,StopProfileSystem=nop}
local methods={}
for _,name in ipairs({'ClearAllPoints','SetAllPoints','SetFrameLevel','SetFrameStrata','SetWidth','SetHeight','SetPoint','SetFacing','SetAlpha','RegisterEvent','UnregisterEvent','SetSequenceTime'})do methods[name]=nop end
function methods:SetParent(parent)self.parent=parent end
function methods:GetParent()return self.parent end
function methods:GetFrameLevel()return 1 end
function methods:GetFrameStrata()return 'MEDIUM'end
function methods:GetWidth()return 40 end
function methods:GetHeight()return 40 end
function methods:SetScript(event,fn)self.scripts[event]=fn end
function methods:SetPosition(z,x,y)self.positions[#self.positions+1]={z,x,y}end
function methods:Show()self.shown=true end
function methods:Hide()self.shown=false end
function Model()return setmetatable({scripts={},positions={},rotation=30,alpha=.7},{__index=methods})end
function CheckPosition(model,z,x,y)
 assert(#model.positions>0,'no native position call')
 for _,p in ipairs(model.positions)do assert(p[1]==z and p[2]==x and p[3]==y,'native SetPosition order')end
end
pool={Acquire=function()return Model()end}
UIParent=Model();region=Model();model=Model()
region.parent=Model()
data={model_x=11,model_y=-7,model_z=.375,rotation=30,model_fileId='synthetic',advance=false}
function createThumbnail()local t=Model();t.model=Model();return t end
group={model=Model(),selectedValues={model_x=11,model_y=-7,model_z=.375,rotation=30},baseObject=data}
function GetAll(object,path,key,default)local value=object[key];if value==nil then return default end;return value end
OptionsPrivate={Private={ValueFromPath=function(object)return object end,
 TraverseLeafsOrAura=function(object)local done=false;return function()if not done then done=true;return object end end end,
 OptionsFrame=function()return nil end}}
frame={UpdateFrameVisible=nop}
for _,name in ipairs({'modelPickerZ','modelPickerX','modelPickerY','modelPickerRotation'})do
 _G[name]={SetValue=nop,editbox={SetText=nop},frame={Show=nop}}
end
'''


def section(path, start, end):
    source = (ROOT / path).read_text(encoding="utf-8-sig")
    return source[source.index(start):source.index(end, source.index(start))]


class Cases:
    engine = None

    def run_source(self, source, check):
        vm = importlib.import_module("lupa." + self.engine).LuaRuntime(unpack_returned_tuples=True)
        vm.execute(MOCK + source + "\n" + check)

    def test_region_initial_and_onshow_callbacks(self):
        source = section("WeakAuras/RegionTypes/Model.lua", "local function ConfigureModel", "local function AcquireModel")
        self.run_source(source, "ConfigureModel(region,model,data);model.scripts.OnShow();assert(#model.positions==2);CheckPosition(model,.375,11,-7)")

    def test_subregion_acquisition_and_preshow(self):
        source = section("WeakAuras/SubRegionTypes/Model.lua", "local function PreShow", "local function CreateModel")
        source += section("WeakAuras/SubRegionTypes/Model.lua", "local function AcquireModel", "local function ReleaseModel")
        self.run_source(source, "model=AcquireModel(region,data);model.region=region;PreShow(model);assert(#model.positions==2);CheckPosition(model,.375,11,-7)")

    def test_thumbnail_initial_onshow_and_icon_zoom_axis(self):
        source = section("WeakAurasOptions/RegionOptions/Model.lua", "local function modifyThumbnail", "local templates =")
        self.run_source(source, "region.model=model;modifyThumbnail(UIParent,region,data);model.scripts.OnShow();assert(#model.positions==2);CheckPosition(model,.375,11,-7);local icon=createIcon();CheckPosition(icon.model,.35,0,0)")

    def test_picker_open_pick_and_saved_axis_values(self):
        source = section("WeakAurasOptions/OptionsFrames/ModelPicker.lua", "  local function SetOnObject", "  function group.Close")
        self.run_source(source, "group:Open(data,{});CheckPosition(group.model,.375,11,-7);group.model.positions={};group:Pick('next',.625,-21,14,90);CheckPosition(group.model,.625,-21,14);assert(data.model_x==-21 and data.model_y==14 and data.model_z==.625)")

    def test_old_xyz_regression_is_detected_in_each_runtime_function(self):
        rows = [
            ("WeakAuras/RegionTypes/Model.lua", "local function ConfigureModel", "local function AcquireModel", "ConfigureModel(region,model,data);CheckPosition(model,.375,11,-7)"),
            ("WeakAuras/SubRegionTypes/Model.lua", "local function PreShow", "local function CreateModel", "model.data=data;model.region=region;PreShow(model);CheckPosition(model,.375,11,-7)"),
            ("WeakAurasOptions/RegionOptions/Model.lua", "local function modifyThumbnail", "local templates =", "region.model=model;modifyThumbnail(UIParent,region,data);CheckPosition(model,.375,11,-7)"),
            ("WeakAurasOptions/OptionsFrames/ModelPicker.lua", "  local function SetOnObject", "  function group.Close", "group:Open(data,{});CheckPosition(group.model,.375,11,-7)"),
        ]
        for path, start, end, check in rows:
            source = section(path, start, end)
            source = source.replace("data.model_z, data.model_x, data.model_y", "data.model_x, data.model_y, data.model_z")
            source = source.replace("self.selectedValues.model_z, self.selectedValues.model_x, self.selectedValues.model_y", "self.selectedValues.model_x, self.selectedValues.model_y, self.selectedValues.model_z")
            with self.subTest(path=path), self.assertRaisesRegex(Exception, "native SetPosition order"):
                self.run_source(source, check)


class Lua51(Cases, unittest.TestCase):
    engine = "lua51"


class LuaJIT(Cases, unittest.TestCase):
    engine = "luajit21"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--root", type=Path)
    options, rest = parser.parse_known_args()
    if options.root:
        ROOT = options.root
    unittest.main(argv=[sys.argv[0]] + rest)
