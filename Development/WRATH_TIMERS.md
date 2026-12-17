# Private timer compatibility

The aura sandbox keeps WeakAuras' private frame queue even when the client has
native `C_Timer`. This is the documented contract exception allowed by the
shared Wrath API preference policy. No global API is replaced and no native
timer is started for this private queue.

`Compatibility.lua` samples `GetTime()` in `WaitFunc`, rounds each delta with
`floor(delta * 1000 + 0.5)`, and carries the rounded remainder to the next frame.
It does not use the frame's `OnUpdate` elapsed argument. An idle queue first
primes its cached length; its first callback can therefore run only on a later
frame. Due callbacks preserve insertion order, including after a long frame.

An absolute native deadline does not preserve those rules. The regression
fixture includes two negative controls: an overdue native timer fires on frame
1 while this queue first fires on frame 2, and a 100 ms timer with 16.6 ms clock
increments fires on private frame 6 versus native frame 7. The fixture varies
the elapsed argument and clock phase independently and includes repeated clock
timestamps. These are contract counterexamples, not measurements of the game
client or a performance claim. A native pump plus an extra frame watchdog would
retain the original work while adding scheduling work; it is not selected.

The private facade still has a 10 ms minimum, upward duration rounding to whole
milliseconds, finite/infinite tickers, shared cancellation and user fields,
container views that compare equal without being `rawequal`, and an `After`
callback container despite `After` returning no handle. The unmodified timer
block from commit `4827ab3a010250e72a555b3a3d0704065f1417bf` is the direct-facade
test oracle in `fixtures/wrath_timer_legacy.lua`.

The wrapper fixes are separate from that scheduler decision. Pending callbacks
follow an aura rename using its current id and existing clone. Deleting an aura
invalidates its wrapper and cancels its schedules, so reusing its name cannot
run old code in the new aura environment. Owner cleanup does not call `Cancel`
on a shared function container, which would cancel another aura's timer too.
Function-container callbacks now receive the same environment wrapping as Lua
functions, while identity, fields and explicit shared cancellation remain
intact. Completed or deleted schedules release their captured values.

Run the actual source tests with:

```text
python -X utf8 -B Development/test_wrath_timers.py
```

The runner uses both Lua 5.1 and LuaJIT. It accepts `--root <extracted installer>`
or `WA_TEST_ROOT` to load production Lua from an actual installer while retaining
the versioned oracle and synthetic client fixture in the test checkout. All
ordinary cases run with absent, complete, partial, mistyped, throwing, nil-return,
inline-callback, duplicate-callback and invalid-handle native API profiles. They
assert zero native scheduler calls. Two explicit negative controls per engine
call the synthetic native scheduler to demonstrate the rejected substitutions.
Custom aura code and native performance are not exercised by these fixtures.
