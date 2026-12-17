"""Actual private timer/wrapper behavior in two engines and the actual installer.

Native API profiles are intentionally never used by the private frame queue:
its sampled rounding, initial priming and ordering are a documented exception.
"""
import argparse
import importlib
import os
from pathlib import Path
import sys
import unittest

TOOLS = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("WA_TEST_ROOT", TOOLS.parent)).resolve()
FIXTURES = TOOLS / "fixtures"
PROFILES = ("absent", "full", "partial", "malformed", "throw", "nil", "inline", "double", "bad_handle")


class Cases:
    backend = None

    def vm(self, profile="full", oracle=False, wrappers=True):
        lua = importlib.import_module("lupa." + self.backend).LuaRuntime(unpack_returned_tuples=True)
        lua.execute((FIXTURES / "wrath_timer_runtime.lua").read_text(encoding="utf-8"))
        lua.globals().InstallNative(profile)
        code = ((FIXTURES / "wrath_timer_legacy.lua") if oracle else ROOT / "WeakAuras/Compatibility.lua").read_text(encoding="utf-8-sig")
        lua.eval("function(code)assert(loadstring(code))('WeakAuras',Private)end")(code)
        if wrappers and not oracle:
            lua.eval("function(code)assert(loadstring(code))('WeakAuras',Private)end")(
                (ROOT / "WeakAuras/AuraEnvironmentWrappedSystems.lua").read_text(encoding="utf-8-sig"))
        return lua

    def check(self, code, profile=None):
        for selected in (PROFILES if profile is None else (profile,)):
            with self.subTest(profile=selected):
                lua = self.vm(selected)
                lua.execute(code)
                self.assertEqual(lua.globals().nativeCalls, 0, "Private scheduler must not claim native use")

    def parity(self, code):
        expected = self.vm(oracle=True, wrappers=False)
        expected.execute(code)
        reference = list(expected.globals().trace.values())
        for profile in PROFILES:
            with self.subTest(profile=profile):
                actual = self.vm(profile)
                actual.execute(code)
                self.assertEqual(list(actual.globals().trace.values()), reference)
                self.assertEqual(actual.globals().nativeCalls, 0)
                self.assertEqual(list(actual.globals().errors.values()), list(expected.globals().errors.values()))

    def test_idle_load_has_no_frame_work_or_native_calls(self):
        self.check("assert(#frames==1 and not frames[1].shown);assert(frames[1].scripts.OnUpdate)")

    def test_first_idle_frame_primes_even_when_already_overdue(self):
        self.parity("""Private.C_Timer.After(0,function(v)assert(type(v)=='table');Trace('after')end)
        Step(.05,.049,'before',.001);assert(#trace==0)
        Step(.10,.099,'before',.001);assert(#trace==1 and not frames[1].shown)""")

    def test_minimum_and_upward_millisecond_duration(self):
        self.parity("""Private.C_Timer.NewTimer(.0101,function()Trace('ceil')end)
        Steps({0,.005,.01,.0104,.0114,.02});assert(#trace==1)""")

    def test_elapsed_argument_is_not_the_sampled_GetTime_delta(self):
        self.parity("""Private.C_Timer.After(.1,function()Trace('sampled')end)
        for i=1,10 do Step(i*.0166,i*.0166-.0007,'before',.001)end
        assert(#trace==1 and trace[1]:find('/6/',1,true))""")

    def test_identical_timestamps_and_late_native_phase(self):
        self.parity("""Private.C_Timer.After(.015,function()Trace('same-clock')end)
        Step(0,0,'after',.04);Step(0,.0001,'after',.04)
        Step(.007,.0065,'after',.0167);Step(.007,.0075,'before',.016)
        Step(.02,.0195,'after',.0001);assert(#trace==1)""")

    def test_fifo_due_dispatch_under_long_frame(self):
        self.parity("""Private.C_Timer.After(.03,function()Trace('first')end)
        Private.C_Timer.After(.02,function()Trace('second')end)
        Steps({.1,.2});assert(trace[1]:find('first',1,true)and trace[2]:find('second',1,true))""")

    def test_repeating_iterations_and_no_catchup_burst(self):
        self.parity("""local count=0;Private.C_Timer.NewTicker(.01,function()count=count+1;Trace('ticker')end,3)
        Steps({.1,.2,.3,.4,.5});assert(count==3 and not frames[1].shown)""")

    def test_cancel_inside_callback_stops_iteration(self):
        self.parity("""Private.C_Timer.NewTicker(.01,function(v)Trace('cancel');v:Cancel()end)
        Steps({.01,.02,.03,.04});assert(#trace==1)""")

    def test_cancel_another_due_timer_in_same_dispatch(self):
        self.parity("""local b;Private.C_Timer.After(.01,function()Trace('a');b:Cancel()end)
        b=Private.C_Timer.NewTimer(.01,function()Trace('b')end);Steps({.01,.02,.03});assert(#trace==1)""")

    def test_timer_created_inside_callback_waits_for_later_frame(self):
        self.parity("""Private.C_Timer.After(.01,function()
          Trace('outer');Private.C_Timer.After(.01,function()Trace('inner')end)
        end);Steps({.01,.02,.04,.05});assert(#trace==2)""")

    def test_handle_equality_raw_inequality_and_shared_fields(self):
        self.parity("""local h;h=Private.C_Timer.NewTimer(.01,function(arg)
          assert(arg==h and not rawequal(arg,h));assert(arg.tag==17);arg.tag=19;Trace('handle')
        end);h.tag=17;Steps({.01,.02});assert(h.tag==19 and not h:IsCancelled())""")

    def test_function_container_identity_and_cancellation(self):
        self.parity("""local q=Private.C_FunctionContainers.CreateCallback(function(arg)assert(arg.x==3);Trace('container')end)
        local a=Private.C_Timer.NewTimer(.01,q);local b=Private.C_Timer.NewTicker(.01,q,2)
        assert(a==q and b==q and not rawequal(a,q));a.x=3;Steps({.01,.02});q:Cancel();Steps({.03,.04});assert(#trace==2 and b:IsCancelled())""")

    def test_after_container_has_handle_argument_but_no_return(self):
        self.parity("""local q;q=Private.C_FunctionContainers.CreateCallback(function(arg)assert(arg==q and not rawequal(arg,q));Trace('after-container')end)
        local result=Private.C_Timer.After(.01,q);assert(result==nil);Steps({.01,.02});assert(#trace==1)""")

    def test_private_invoke_and_readonly_methods(self):
        self.check("""local n=0;local q=Private.C_FunctionContainers.CreateCallback(function(a,b)n=a+b end)
        q:Invoke(2,3);assert(n==5);q:Cancel();q:Invoke(7,8);assert(n==5)
        assert(not pcall(function()q.Cancel=17 end))""")

    def test_invalid_arguments_and_cancel_timer_contract(self):
        self.check("""local t=Private.C_Timer
        assert(not pcall(t.NewTimer,'bad',function()end));assert(not pcall(t.After,.1,17))
        assert(not pcall(t.NewTicker,.1,function()end,0));assert(not pcall(t.NewTicker,.1,function()end,1.5))
        assert(not pcall(t.CancelTimer,{}));assert(t.CancelTimer({},true)==nil)
        local h=t.NewTimer(.1,function()end);t.CancelTimer(h);assert(h:IsCancelled())""")

    def test_multiple_independent_handles_and_callback_error(self):
        self.parity("""local a=Private.C_Timer.NewTimer(.01,function()error('expected')end)
        local b=Private.C_Timer.NewTimer(.01,function()Trace('survivor')end)
        assert(a~=b);Steps({.01,.02,.03});assert(#trace==1 and #errors==1)""")

    def test_wrapper_activates_correct_id_clone_and_restores_context(self):
        self.check("""regions['A/c']={tag='A-clone'};Private.active='outside'
        local w=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','A','c')
        w.NewTimer(.01,function()assert(Private.active=='A-clone');Trace('scope')end)
        Steps({.01,.02});assert(Private.active=='outside'and #trace==1)""")

    def test_wrapper_function_container_keeps_shared_fields_and_identity(self):
        self.check("""regions['A/c']={tag='A-clone'}
        local q=Private.C_FunctionContainers.CreateCallback(function(arg)assert(Private.active=='A-clone'and arg.marker==7);arg.marker=9;Trace('wrapped-container')end)
        local w=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','A','c');local h=w.NewTimer(.01,q)
        assert(h==q and not rawequal(h,q));q.marker=7;Steps({.01,.02});assert(q.marker==9 and #trace==1)""")

    def test_wrapper_same_container_two_owners_have_distinct_contexts(self):
        self.check("""regions['A/']={tag='A'};regions['B/']={tag='B'}
        local q=Private.C_FunctionContainers.CreateCallback(function()Trace(Private.active)end)
        local a=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','A','');local b=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','B','')
        local h1=a.NewTimer(.01,q);local h2=b.NewTimer(.01,q);assert(h1==h2 and h1==q)
        Steps({.01,.02});assert(trace[1]:find('A/',1,true)and trace[2]:find('B/',1,true))""")

    def test_wrapper_user_cancel_propagates_shared_container(self):
        self.check("""regions['A/']={tag='A'};regions['B/']={tag='B'}
        local q=Private.C_FunctionContainers.CreateCallback(function()Trace('unexpected')end)
        local a=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','A','');local b=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','B','')
        local h=a.NewTimer(.01,q);b.NewTimer(.01,q);h:Cancel();Steps({.01,.02});assert(q:IsCancelled()and #trace==0)""")

    def test_wrapper_delete_cancels_only_own_schedule_not_shared_container(self):
        self.check("""regions['A/']={tag='A'};regions['B/']={tag='B'}
        local q=Private.C_FunctionContainers.CreateCallback(function()Trace(Private.active)end)
        local a=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','A','');local b=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','B','')
        a.NewTicker(.01,q);b.NewTimer(.01,q);Fire('Delete','uidA','A');regions['A/']=nil
        Steps({.01,.02,.03});assert(#trace==1 and trace[1]:find('B/',1,true)and not q:IsCancelled()and not frames[1].shown)""")

    def test_wrapper_rename_uses_new_id_with_existing_clone(self):
        self.check("""regions['Old/clone']={tag='old'}
        local w=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','Old','clone')
        w.NewTimer(.01,function()assert(Private.active=='new');Trace('renamed')end)
        Fire('Rename','uid','Old','New');regions['Old/clone']=nil;regions['New/clone']={tag='new'}
        assert(w==Private.AuraEnvironmentWrappedSystem.Get('C_Timer','New','clone'))
        Steps({.01,.02});assert(#trace==1)""")

    def test_wrapper_delete_recreate_does_not_run_old_callback_in_new_aura(self):
        self.check("""regions['A/c']={tag='old'};local w=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','A','c')
        w.After(.01,function()Trace('old')end);w.NewTicker(.01,function()Trace('old-ticker')end)
        Fire('Delete','oldUID','A');regions['A/c']={tag='new'}
        local n=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','A','c');assert(n~=w)
        n.NewTimer(.01,function()assert(Private.active=='new');Trace('new')end)
        Steps({.01,.02,.03,.04});assert(#trace==1 and trace[1]:find('new/',1,true)and not frames[1].shown)""")

    def test_deleted_cached_wrapper_cannot_create_live_ticker(self):
        self.check("""local w=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','A','')
        Fire('Delete','uid','A');w.NewTicker(.01,function()Trace('unexpected')end)
        Steps({.01,.02,.03});assert(#trace==0 and not frames[1].shown)""")

    def test_delete_inside_callback_stops_repeating_owner(self):
        self.check("""regions['A/']={tag='A'};local w=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','A','')
        w.NewTicker(.01,function()Trace('once');Fire('Delete','uid','A')end)
        Steps({.01,.02,.03,.04});assert(#trace==1 and not frames[1].shown)""")

    def test_wrapper_error_restores_outer_environment(self):
        self.check("""regions['A/']={tag='A'};Private.active='outside';local w=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','A','')
        w.NewTimer(.01,function()error('callback error')end);Steps({.01,.02})
        assert(Private.active=='outside'and #errors==1 and errors[1]:find('A:Callback function:',1,true))""")

    def test_wrapper_error_handler_throw_also_restores_environment(self):
        self.check("""regions['A/']={tag='A'};Private.active='outside';handlerThrows=true
        local w=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','A','');w.NewTimer(.01,function()error('callback error')end)
        Steps({.01,.02});assert(Private.active=='outside'and #errors==2)""")

    def test_wrapper_returned_handle_invoke_keeps_context(self):
        self.check("""regions['A/c']={tag='A-clone'};Private.active='outside'
        local w=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','A','c')
        local h=w.NewTimer(.1,function(arg)assert(Private.active=='A-clone');Trace('invoke')end)
        h:Invoke(17);assert(Private.active=='outside'and #trace==1);h:Cancel()""")

    def test_scoped_handle_scheduled_directly_keeps_original_context(self):
        self.check("""regions['A/c']={tag='A-clone'};Private.active='outside'
        local w=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','A','c')
        local h=w.NewTimer(.01,function()assert(Private.active=='A-clone');Trace('scoped')end)
        local direct=Private.C_Timer.NewTimer(.01,h);assert(direct==h and not rawequal(direct,h))
        Steps({.01,.02});assert(#trace==2 and Private.active=='outside')""")

    def test_scoped_handle_nested_wrapper_restores_both_environments(self):
        self.check("""regions['A/']={tag='A'};regions['B/']={tag='B'};Private.active='outside'
        local a=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','A','')
        local b=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','B','')
        local h=a.NewTimer(.01,function()assert(Private.active=='A');Trace('scoped')end)
        local nested=b.NewTimer(.01,h);assert(nested==h)
        Steps({.01,.02});assert(#trace==2 and Private.active=='outside'and #Private.stack==0)""")

    def test_rename_error_handler_uses_current_id(self):
        self.check("""regions['Old/c']={tag='old'};Private.active='outside'
        local w=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','Old','c')
        w.NewTimer(.01,function()error('renamed error')end)
        Fire('Rename','uid','Old','New');regions['Old/c']=nil;regions['New/c']={tag='new'}
        Steps({.01,.02});assert(Private.active=='outside'and #errors==1 and errors[1]:find('New:Callback function:',1,true))""")

    def test_completed_and_deleted_schedules_release_captured_values(self):
        self.check("""local w=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','A','')
        local seen=setmetatable({},{__mode='v'})
        do local marker={};seen[1]=marker;w.NewTimer(.01,function()assert(marker)end)end
        do local marker={};seen[2]=marker;w.NewTicker(.01,function()assert(marker)end)end
        Steps({.01,.02});Fire('Delete','uid','A');Steps({.03,.04})
        collectgarbage('collect');collectgarbage('collect')
        assert(seen[1]==nil and seen[2]==nil and not frames[1].shown)""")

    def test_wrappers_for_different_clones_are_distinct(self):
        self.check("""regions['A/1']={tag='one'};regions['A/2']={tag='two'}
        local a=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','A','1');local b=Private.AuraEnvironmentWrappedSystem.Get('C_Timer','A','2')
        assert(a~=b);a.After(.01,function()assert(Private.active=='one');Trace('one')end)
        b.After(.01,function()assert(Private.active=='two');Trace('two')end);Steps({.01,.02});assert(#trace==2)""")

    def test_native_first_idle_phase_negative_control(self):
        lua = self.vm()
        lua.execute("""C_Timer.NewTimer(.01,function()Trace('native')end)
        Private.C_Timer.NewTimer(.01,function()Trace('private')end)
        Step(.05,.049,'before',.001);assert(#trace==1 and trace[1]:find('native/',1,true))
        Step(.10,.099,'before',.001);assert(#trace==2 and trace[2]:find('private/',1,true))""")

    def test_absolute_native_deadline_negative_control(self):
        lua = self.vm()
        lua.execute("""C_Timer.NewTimer(.1,function()Trace('native-absolute')end)
        Private.C_Timer.NewTimer(.1,function()Trace('private-rounded')end)
        for i=1,7 do Step(i*.0166,i*.0166-.0007,'before',.001)end
        assert(#trace==2 and trace[1]:find('private-rounded/6/',1,true)and trace[2]:find('native-absolute/7/',1,true))""")


class Lua51Timers(Cases, unittest.TestCase):
    backend = "lua51"


class LuaJITTimers(Cases, unittest.TestCase):
    backend = "luajit21"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--root")
    args, remaining = parser.parse_known_args()
    if args.root:
        ROOT = Path(args.root).resolve()
    unittest.main(argv=[sys.argv[0]] + remaining)
