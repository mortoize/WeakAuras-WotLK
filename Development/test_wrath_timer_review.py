"""Independent adversarial review of actual timer ownership/scope code.

Exercises cancellation, reentrant errors, rename/delete/recreate, shared
containers and callback lifetimes. Native profiles are models; this does not
claim native C timings. Private frame scheduling remains an accepted exception.
"""
import argparse
import importlib
import os
import sys
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("WA_TEST_ROOT", TOOLS.parent))


class Cases:
    engine = None

    def vm(self, wrapper_mutation=None):
        lua = importlib.import_module("lupa." + self.engine).LuaRuntime(unpack_returned_tuples=True)
        lua.execute((TOOLS / "fixtures/wrath_timer_runtime.lua").read_text(encoding="utf-8"))
        lua.globals().InstallNative("full")
        load = lua.eval("function(code)assert(loadstring(code))('WeakAuras',Private)end")
        load((ROOT / "WeakAuras/Compatibility.lua").read_text(encoding="utf-8-sig"))
        wrapper = (ROOT / "WeakAuras/AuraEnvironmentWrappedSystems.lua").read_text(encoding="utf-8-sig")
        load(wrapper_mutation(wrapper) if wrapper_mutation else wrapper)
        return lua

    def check(self, code):
        lua = self.vm()
        lua.execute(code)
        self.assertEqual(lua.globals().nativeCalls, 0)

    def test_shared_container_delete_during_dispatch_preserves_other_owner(self):
        self.check("""regions['A/']={tag='A'};regions['B/']={tag='B'};Private.active='outer'
         local a=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','A','')
         local b=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','B','')
         local q=Private.C_FunctionContainers.CreateCallback(function(arg)
          Trace(Private.active);if Private.active=='B'then Fire('Delete','uidA','A')end
         end)
         a.NewTicker(.01,q);b.NewTimer(.01,q);a.NewTimer(.01,q)
         Steps({.01,.02,.03,.04});assert(#trace==2 and trace[1]:find('A/',1,true)and trace[2]:find('B/',1,true))
         assert(not q:IsCancelled()and not frames[1].shown and Private.active=='outer'and #Private.stack==0)
         b.NewTimer(.01,q);Steps({.05,.06});assert(#trace==3)
        """)

    def test_callback_delete_recreate_same_id_cannot_capture_old_pending_scope(self):
        self.check("""regions['A/c']={tag='old'};Private.active='outer'
         local old=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','A','c')
         old.NewTicker(.01,function()
          assert(Private.active=='old');Trace('old-once');Fire('Delete','oldUID','A')
          regions['A/c']={tag='new'};local fresh=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','A','c')
          fresh.NewTimer(.01,function()assert(Private.active=='new');Trace('new-once')end)
          old.NewTicker(.01,function()error('deleted wrapper revived')end)
         end)
         Steps({.01,.02,.03,.04,.05});assert(#trace==2 and #errors==0 and not frames[1].shown)
         assert(Private.active=='outer'and #Private.stack==0)
        """)

    def test_rename_chain_in_callback_and_reentrant_error_handler(self):
        self.check("""regions['A/c']={tag='A'};regions['B/c']={tag='B'};Private.active='outer'
         local a=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','A','c')
         local b=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','B','c')
         local bh=b.NewTimer(99,function()assert(Private.active=='B');Trace('nested-handler')end)
         Private.GetErrorHandlerId=function(id)
          assert(id=='Final');return function(err)
           assert(Private.active=='A');bh:Invoke();assert(Private.active=='A')
           errors[#errors+1]=id..':'..tostring(err)
           local final=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','Final','c')
           final.After(.01,function()assert(Private.active=='Final');Trace('after-error')end)
          end
         end
         a.NewTimer(.01,function()
          Fire('Rename','uid','A','Intermediate');Fire('Rename','uid','Intermediate','Final')
          regions['A/c']=nil;regions['Final/c']={tag='Final'};error('expected callback')
         end)
         Steps({.01,.02,.03,.04});bh:Cancel();Steps({.05})
         assert(#trace==2 and #errors==1 and errors[1]:find('Final:',1,true))
         assert(Private.active=='outer'and #Private.stack==0 and not frames[1].shown)
        """)

    def test_error_handler_delete_recreate_then_throw_restores_scope(self):
        self.check("""regions['A/']={tag='old'};Private.active='outer'
         local a=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','A','')
         Private.GetErrorHandlerId=function(id)return function()
          Fire('Delete','old','A');regions['A/']={tag='new'}
          local n=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','A','')
          n.NewTimer(.01,function()assert(Private.active=='new');Trace('recovered')end)
          error('review handler throws')
         end end
         a.NewTicker(.01,function()assert(Private.active=='old');error('review callback throws')end)
         Steps({.01,.02,.03,.04});assert(#trace==1 and #errors==1)
         assert(Private.active=='outer'and #Private.stack==0 and not frames[1].shown)
        """)

    def test_nested_invoke_preserves_nil_arity_fields_and_outer_context(self):
        self.check("""regions['A/1']={tag='A1'};regions['B/2']={tag='B2'};Private.active='outer'
         local a=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','A','1')
         local b=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','B','2')
         local q=Private.C_FunctionContainers.CreateCallback(function(...)
          assert(Private.active=='A1'and select('#',...)==4)
          local x,y,z,t=...;assert(x==12 and y==nil and z==34 and t==nil);Trace('nil-arity')
         end)
         local h=a.NewTimer(99,q);local outer=b.NewTimer(.01,function()
          assert(Private.active=='B2');h:Invoke(12,nil,34,nil);assert(Private.active=='B2')
         end)
         Steps({.01,.02});h:Cancel();Steps({.03});assert(#trace==1)
         assert(Private.active=='outer'and #Private.stack==0 and not frames[1].shown)
        """)

    def test_wrapped_handle_direct_reschedule_is_owned_and_cancelled(self):
        self.check("""regions['A/c']={tag='A'};Private.active='outer'
         local a=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','A','c')
         local h=a.NewTimer(99,function()error('deleted callback ran')end)
         Private.C_Timer.NewTicker(.01,h);Fire('Delete','uid','A');Steps({.01,.02,.03})
         h:Invoke();assert(#errors==0 and not frames[1].shown and Private.active=='outer')
        """)

    def test_clone_rename_delete_keeps_other_owner_shared_container_live(self):
        self.check("""regions['A/1']={tag='A1'};regions['A/2']={tag='A2'};regions['B/']={tag='B'}
         local q=Private.C_FunctionContainers.CreateCallback(function()Trace(Private.active)end)
         local a1=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','A','1')
         local a2=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','A','2')
         local b=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','B','')
         a1.NewTicker(.01,q);a2.NewTicker(.01,q);b.NewTimer(.01,q)
         Fire('Rename','uid','A','Z');Fire('Delete','uid','Z')
         Steps({.01,.02,.03});assert(#trace==1 and trace[1]:find('B/',1,true))
         assert(not q:IsCancelled()and not frames[1].shown)
        """)

    def test_completed_and_deleted_callbacks_release_with_cached_wrappers(self):
        self.check("""regions['A/']={tag='A'};local w=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','A','')
         local weak=setmetatable({},{__mode='v'})
         do local payload={};weak[1]=payload;w.After(.01,function()assert(payload)end)end
         do local payload={};weak[2]=payload;w.NewTicker(.01,function()assert(payload)end)end
         Steps({.01,.02});Fire('Delete','uid','A');Steps({.03,.04})
         collectgarbage('collect');collectgarbage('collect');assert(weak[1]==nil and weak[2]==nil)
         assert(not frames[1].shown);w.NewTicker(.01,function()error('cached owner inactive')end)
         Steps({.05,.06});assert(#errors==0 and not frames[1].shown)
        """)

    def test_deleting_one_owner_does_not_cancel_unwrapped_shared_container(self):
        self.check("""regions['A/']={tag='A'};Private.active='outer'
         local q=Private.C_FunctionContainers.CreateCallback(function()Trace(Private.active)end)
         local w=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','A','')
         w.NewTicker(.01,q);local h=Private.C_Timer.NewTimer(.01,q)
         Fire('Delete','uid','A');Steps({.01,.02,.03});assert(#trace==1 and trace[1]:find('outer/',1,true))
         assert(not q:IsCancelled()and h==q and not frames[1].shown)
        """)

    def test_controls_catch_missing_owner_cancel_and_scope_restore(self):
        lua = self.vm(lambda text: text.replace("for cancel in pairs(owner.pending) do cancel() end", ""))
        with self.assertRaisesRegex(Exception, "deleted ticker leaked"):
            lua.execute("""local w=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','A','')
             w.NewTicker(.01,function()end);Fire('Delete','uid','A');Steps({.01,.02,.03})
             assert(not frames[1].shown,'deleted ticker leaked')""")
        lua = self.vm(lambda text: text.replace("Private.ActivateAuraEnvironment()", "-- removed restore"))
        with self.assertRaisesRegex(Exception, "outer scope lost"):
            lua.execute("""regions['A/']={tag='A'};Private.active='outer'
             Private.AuraEnvironmentWrappedSystem.Get('C_Timer','A','').After(.01,function()end)
             Steps({.01,.02});assert(Private.active=='outer','outer scope lost')""")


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
