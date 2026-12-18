# Optional WrathClassicAPI backend

This port keeps Interface 30300 and its original Lua 5.1/LuaJIT behavior without
WrathClassicAPI. Capability and record validation select the optional native
backend; architecture, client bitness and a version marker do not select it.
Working native APIs and other addons' tables are left untouched. Missing or
unusable pool factories are backfilled during initialization.

## Aura consumers

BuffTrigger2 can use native aura records and UNIT_AURA_DELTA behind its existing
scan/state queue. A canonical GUID cache fans out to valid token bindings.
Legacy-only notices request one coalesced rescan per GUID in the original next
WA state tick. Native-only updates use instance lookup, without a full scan.
Rebinding, world changes, hidden units, malformed deltas, partial capability and
tooltip failure invalidate native state and retain/recover the legacy route.

Cache validity also includes the current C_UnitAuras namespace and bulk/instance/filter
functions, UnitGUID/UnitExists/UnitIsVisible and tooltip providers. A replacement
requests a fresh full snapshot for existing GUID aliases in the original next
tick; incoming deltas from an unknown prior generation are not applied to it.
Staged bulk/delta data and tooltip reads are rejected on provider changes during
execution. Failed-read retry gates are not reset by repeated replacements.
Stable providers retain delta-only reads and no idle per-unit GUID/API polling.
Missing/partial providers retain legacy fallback and demand-driven recovery.

Instance IDs are not legacy indices. Native state uses auraInstanceID with a
GUID guard and the native tooltip method. Clone cleanup, trigger backlinks and
NoMatch clear the same identity. Ambiguous equal-priority selection retains
legacy scan order. Multi-target CLEU remains its existing sourceGUID/spell
ledger; its live augmentation uses a separate fresh native-index adapter with
legacy fallback, rather than a potentially older canonical snapshot.

Public rank/consolidation and any-rank-name tuple helpers retain their original
ABI. The installed custom-aura audit found no direct state.index/unitAuraIndex
consumer requiring conversion. Native payload tables are borrowed read-only;
the cache owns its validated copies.

## Combat log and geometry

Private.GetCombatLogEventInfo is called inside each actual event ingress,
before fanout or deferred work. Valid native11 headers become the existing8
header plus the complete payload. Native errors, malformed/stale data and
missing capability preserve the original callback arguments exactly once.
There is no timestamp deduplication: equal callbacks may be two real hits.
The embedded LibMortoizeWrathAPI-1.0 owns normalization. API1/minor1 requires
at least8 supplied fields as the complete callback-context reference. Native-only
and shorter inputs return no values, including plausible UNIT_DIED or SWING_DAMAGE
payloads. This deliberately tightens the earlier candidate: payload shape does
not establish current C callback identity after reentrancy. Missing, partial or
throwing helper code cannot reopen the old native-only path.
Public queued events never re-read the native getter. Their queue stores the
argument count so internal and trailing nil values survive scheduling.

WeakAuras.GetWrathTargetRange(swingType) returns boolean/nil plus a bounded status reason.
The optional selector accepts MainHand (the unchanged default), OffHand or Ranged,
or the corresponding validated Enum.PlayerSwingType numeric value. Ranged
means the equipped ranged weapon/autoattack only. Relics/sigils/totems are
NOT_RANGED_WEAPON; missing item metadata remains unknown. This is not spell
range: learned offensive spells still require the engine IsSpellInRange index
overload, since the current API has no verified native spell-range equivalent.
It is a protected passive current-target read: attackability, visibility and
pre/post identity are checked. It never changes EnableRangeCheck. Nil means
unknown; the aura keeps its original range fallback.

WeakAuras.GetWrathTargetDirection returns a fresh validated record or nil:
angleDegrees (+left/-right), half, direction, distance2D, distanceSquared,
heightDifference, distance3D, playerFacingRadians, targetBearingRadians and
sampleTime. Distances are geometric unit-center yards, not hitbox/melee reach.
Both heading fields use world north in radians [0,2pi), with bearing from player
to target. The current client exposes no target-own-facing getter; no guessed
UnitFacing-like function or inferred movement/model heading is used. It exposes no GUID or coordinates. Both
friendly and enemy targets are supported when the native data is valid.
Relative geometry does not establish attack success or the target's facing.

## Private timer exception and lifecycle fix

The private timer facade retains its original frame scheduler even with native
C_Timer, because first-idle priming, sampled millisecond rounding and due FIFO
order are not equivalent to native deadlines. See WRATH_TIMERS.md and its
negative trace controls. This is a compatibility exception, not nominal native
use or a performance claim.

Pending wrapper callbacks now follow renames and are invalidated on deletion,
including name reuse. Function-container identity/cancel/fields remain shared,
but scheduling scope belongs to the originating aura. Cleanup releases
captured callback state without cancelling another owner's shared container.

## Candidate checks

Development/mortoize_release.py ci requires the existing Lua suites, complete
Lua5.1/LuaJIT compilation and all configured Python source/consumer/review suites. The
same behavior suites run against the actual extracted installer. Synthetic
client/native responses and operation counts are clearly separated from live
render/combat/raid/FPS acceptance. The private installed-aura repository adds
all23 real import-codec roundtrips and its actual Attack Indicator integration.

The feature includes upstream72591b1 (Model X/Y/Z order) through a normal merge.
Original upstream authors, licenses and frozen embedded library bytes remain.

## Shared helper and independent capabilities

WRATH_HELPER.md and wrath-helper-lock.json record the embedded source pin,
license, callback boundary and partial-profile contracts. The library adds no
shared cache, event frame, timer or dispatcher. A higher compatible LibStub minor
may be supplied by another addon. Raw library objects/capture records are not
added to WA public/override tables; existing general LibStub access is unchanged.

Internal nameplate and TTS consumers use separate HasNamePlateAPI and
HasTextToSpeechAPI booleans. IsAwesomeEnabled keeps its2/1/false aggregate ABI.
Nameplate event registration is atomic and recoverable; registration success is
not dispatch qualification. Missing/error/scalar native nameplate results use
the name-based host fallback without changing frozen LibGetFrame code.

Pools.lua builds a coherent local fallback family and preserves each usable
native factory. Cold shape checks create pool objects without acquiring frames
or installing scripts. The required Acquire/Release/reset/reuse paths use actual
LibCustomGlow and DynamicGroup consumers in tests; current x64 pool behavior and
full UI workload still require native qualification.

## Precise numeric display distance

GetWrathUnitDistance(unit) is a protected, uncached unit-center geometry read,
independent of player facing or attackability. Zero/self/friendly units are valid.
GetWrathDisplayDistance(unit) uses a passive 0.1s/64-key display cache with GUID,
visibility, API identity and clock guards. It returns fresh copies, no raw IDs.
The Range Check state exposes additive nativeDistance, nativeDistanceKind and
nativeDistanceSampleTime fields. Original min/max hitbox intervals, range
thresholds and CheckRange conditions keep their existing meaning. Numeric aura
displays can use the native value while retaining their original color rules.
