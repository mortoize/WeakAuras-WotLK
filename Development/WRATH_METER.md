# Explicit addon measurement · WeakAuras

Load order is WrathClassicAPI.lua, BuffTrigger2.lua, GenericTrigger.lua. No added
event listener, timer, saved setting or global replacement. The fork reads
MortoizeLabMeter during active Lua Lab v1 sessions. Missing, incomplete or
invalid observers do not enable the experiment. Observer calls use pcall.
The meter receives fixed keys, amounts, timing tokens and synchronous
computations that return booleans. With explicit profiling it also receives
the saved display UID and an optional trigger number in memory. No display
name, game GUID, unit name, position or event argument is reported.

## Scopes and counters

The outer scopes are read, apply, project and cleu. A duration is only
finished if Start returned a token. The aura scopes surround the original
protected calls and include failed attempts. The CLEU scope measures the
unpaused generic trigger ingress, including the early subtype filter.

- read_request counts seed, legacy, full-delta, repair and invalid-payload
  requests. Repeated notices can collapse to one read. read counts actual
  attempts, bulk_rows counts records received. seed, full_delta, bad_payload,
  rebind, provider_swap and recovery give diagnostic context. A rebind is an
  observed GUID switch while a binding exists. A provider swap is tracked when
  canonical entries already exist.
- apply counts protected delta calls. changed_help and changed_harm count
  additions, removals and changed records by filter in full and delta paths.
  Full comparisons are performed in all measurement modes, including baseline.
  These comparisons add observer cost.
- legacy_delta and delta_legacy count notifications preceded by the other type
  for the same canonical entry since its flush. multi_delta counts subsequent
  deltas. legacy_only counts flushes with no delta and alias counts notices
  when more than one token shares the entry. Event order never authorizes
  dropping a required full read.
- scan_unit counts ScanUnit calls, project counts native filter projections,
  project_rows counts calls to UpdateMatchData, skip_rows counts bypassed rows,
  trigger_checks counts CheckScanFuncs loop iterations. Group scans made
  directly through ScanGroupUnit are outside scan_unit.
- cleu counts generic callbacks and cleu_skip counts rejected subtypes there.
  cleu_normalize counts shared helper attempts across WA. cleu_fallback counts
  complete callbacks for which the boundary returns its supplied tuple instead
  of an accepted helper result. The helper can also internally return legacy
  data. This metric cannot distinguish its internal source.
- cd_read counts raw GetSpellCooldown calls including 61304 and 5019.
  cd_repeat counts an additional numeric 61304 or 5019 in the same full pass.
  SpellDetails and the rune registry already use unique keys. rune_read
  counts physical rune reads. charge_read counts GetSpellCount, the 3.3.5a
  source behind the cached charge accessor. No additional cache spans updates,
  callbacks, timer reentry, rank changes, spec changes or spellbook events.
- target_direction, unit_distance and display_distance count entry into their
  respective readers. distance_hit counts display cache hits. Existing freshness
  and geometry contracts stay unchanged.

The cd, charge and rune scopes measure physical cooldown, spell count and rune
queries. gcd_read and shoot_read count specific cooldown probes. cd_cycles
counts full cooldown passes. cleu_filter measures interest checks and
cleu_adapter covers normalization including internal meter work up to dispatch.
cleu_interested includes forwarded short events counted by cleu_short.
These nested times cannot be added to the surrounding cleu scope.

## Session modes

Baseline executes the existing complete projection. Candidate can bypass
UpdateMatchData on consecutive stable player revisions or a single incremental
revision followed by a fresh mandatory bulk read from the same provider.
Changed intermediate rows are excluded even when the final fields match.
The row must have the same instance and matching projected fields, no tooltip
and no same-tick lastChanged marker. skip_rows counts unreferenced rows.
skip_watched requires an exact single spell watch in showOne mode with a
unique matching owner and reverse link. Clones remain fully projected.
The watch must be a simple name or spell watch, without a group, custom scan,
time predicate, role or raid marker dependency. Source is limited to the player
or no source. The timestamp still advances. Removed entries always go through
the original reverse-index cleanup. Changed keys run the original evaluation,
including reselection, even if the previous identity was different.

Verify retains original trigger dispatch. It cross-checks the skip predicate
against UpdateMatchData, then uses a separate read-only snapshot for eligible
delta-only comparisons at flush. This extra read is excluded from read and
bulk_rows. Mixed notifications retain the authoritative full read. A changed
binding, revision, dirty watermark or provider counts as unstable. verify_ok
counts equal snapshots, verify_diff counts discrepancies. A mismatch requests
a rebuild. A second snapshot mismatch disables experimentation for that entry
until it is discarded. A disproven skip predicate blocks it immediately.
No verification result fires a duplicate trigger or publishes a second clone.

## Paired observations

In verify mode a batch with both legacy and incremental notifications is
checked at the real full read, including an early Ensure. Before querying
the provider the reader copies both delta maps. The comparison covers
both directions by instance ID and every field consumed by the projection.
There is no second read or second dispatch. pair_ok and pair_diff count
stable matches and differences. An intervening legacy-only change can
legitimately produce a difference. pair_repair counts differences resolved
by committing that same authoritative read. After two differences pair_block
stops paired comparisons for that entry in this measurement. Unpaired updates
keep their original rules. pair_skip includes full invalidations, missing
seeds and blocked pairs. pair_unstable covers binding drift, provider changes,
failed reads and interrupted observations. Counts are per observed batch,
not per incoming event. Discarded bindings can disappear before a read.

In candidate mode coalesced counts only validated explicit full delta
invalidations whose Apply call was omitted because a full read was already
pending. It counts neither saved reads nor ordinary incremental deltas.
Those can still affect tooltip and priority consumers before the read.

## Matched rows and full-read hypotheses

elide_probe counts verify batches with one bound token, one incremental delta
that advanced the revision and one legacy event. elide_match is retrospective
agreement and elide_reject is a counterexample. Both orders admit a silent
change to a stack or an unrelated aura between notifications and the read.
There is no event-to-snapshot revision contract. No full read is dropped and
neither counter estimates realized savings.

In candidate mode project_cached counts existing changed rows that reuse
the player name and player-caster flag sampled within this projection.
Only simple player watches with a player or absent caster qualify. Changed
rows still run the complete original mutation, cleanup and trigger checks.

In verify mode with the optional matched flag, two isolated row stores each
receive a copy of the pre-update fields and private forward, reverse and
dirty maps. The baseline uses the normal updater. The candidate first runs
the live decision and then skips a stable row, updates with sampled facts or
uses the normal updater. This times row work including the decision and the
protected call. Snapshot copies, per-pass player sampling, equality checks,
dispatch and display rendering are outside these paired timings. The outer
project scope includes diagnostic overhead. Run separate baseline and
candidate sessions to compare actual pass costs.

The Lab controls call order and sample limits. CanMatch is checked before
allocation when available. Timed rows require existing records, no tooltip,
and either no references or a single unambiguous owner and reverse link.
No trigger callback runs on the copies. The live original update still runs
once. row_same and row_changed count matched rows by the updater result.
row_diff includes faults and differences in booleans, row fields or reverse
links. It stops this entry's matched measurements in the current session.
A controlled field mutation tests the case where both booleans still agree.

## Explicit per-display sessions

Only a baseline session with profile enabled can start per-display samples.
The optional AuraStart and AuraFinish calls receive the current saved display
UID, a fixed category, an optional numeric trigger number and an opaque token.
Missing UIDs are skipped. The Lab owns the temporary local UID mapping and
nesting. No profiling hook, persistent index or display change is installed.

- custom and trigger measure a generic custom or built-in RunTriggerFunc call
  including state computation, untrigger checks and watcher queuing. The
  custom_frame and trigger_frame variants include only actual FRAME_UPDATE
  executions after throttling. custom_cleu and trigger_cleu identify actual
  combat-log executions. Delayed callbacks count when executed. OPTIONS is
  excluded. Aura2 scans and third-party frame scripts are outside this scope.
- text times the custom text call after progress values are prepared. action
  covers custom init, load, unload, start and finish callbacks. tick wraps
  FrameTick subregion notification and can contain nested text work.
- event_dispatch and frame_dispatch wrap the generic interested display loop.
  unit_dispatch includes the unit event lookup. cleu_dispatch starts after
  normalization and covers the normal ScanEvents call. state_update covers
  UpdatedTriggerState for loaded displays, including applying visible changes
  and sending watched triggers. These scopes overlap and cannot be summed.
- row_fast compares private copies using the original updater and a version
  that reuses sampled player facts and binding GUID. fast_same and fast_changed
  count agreements by update result. fast_diff includes failed comparisons.
  Per-pass setup and copying are outside the paired timing.
- cleu_direct compares copying the supplied arguments against a separate
  protected native getter and 11-to-8 header conversion. direct_ok,
  direct_diff, direct_missing and direct_error give diagnostic context.
  This extra getter is observer work inside adapter timing. It never delivers
  a second event to the trigger engine. Neither comparison enables a live
  optimization or establishes a raid performance gain.

## RC5 live behavior

The default path and explicit profile now pass a complete validated 3.3.5
combat log callback through unchanged (cleu_direct_hit). Incomplete or
ambiguous headers retain the previous checks. Ordinary baseline and verify
sessions exercise the prior adapter. An explicit profile can sample the
getter for comparison without dispatching its output.

On eligible stable player rows the live path can reuse sampled player facts
during a single projection (fast_live). Initial loads, changes, recovery,
watch changes and callbacks retain their guards. Ordinary baseline and
verify stay on the original updater. The earlier candidate mode continues
to exercise its separate skipping experiment.

power_frame and range_frame count actual built-in generic frame executions
during profiling. The player Power overlay reads costs on cast, queue and
display-power events. cost_reuse requires the exact existing direction,
width, offset and bounds for the original single overlay. Changed values
including zero and absent costs are still processed immediately. The
Range Check prototype reads scalar native distance, kind and timestamp
from the same cache. Hitbox bounds, operators, sample freshness, partial
API behavior and per-frame cadence are unchanged.

text_reuse and text_write count SubText tick decisions. Only an identical
formatted value that still matches the live font string can avoid SetText.
Normal updates still write. Anchors, formatters and custom text callbacks
keep their existing schedules. The generic trigger engine now constructs
trigger error context on failure and avoids preparing handlers for absent
activation functions. Malformed custom state and ignored party units
close the profile sample before returning.

## RC6 tick costs

SubText can reuse formatted output only for the built-in plain %p whole-second
timed formatter with threshold zero, legacy rounding and no timepoint conversion.
The real progress getter runs every tick. Only positive values through 60
seconds with an unchanged integer part can hit. Paused states use the live
remaining value. Explicit p values, static progress, hidden states, replaced
formatters, fractional precision and numbered symbols retain normal formatting.
text_format_reuse counts those hits. text_anchor_reuse requires the exact
built-in aura bar point method and a verified single CENTER anchor to the
current bar with matching offsets. Other anchors keep their regular path.

Optional PhaseStart and PhaseFinish calls run only on sampled profile frames.
format covers text expansion, font presence and raid markers. get times an
actual live text comparison, set an actual write and anchor the validation
or repair. power and range cover protected generated trigger calls. cost
covers the Power overlay including its reuse decision. It does not time the
spell cost getter. Phase times overlap the surrounding tick and trigger
samples. Their sum cannot represent full frame cost.

## Reproduction

Run python -B Development/mortoize_release.py ci. The source and installer
suites execute both Lua engines. test_wrath_meter.py checks 0/1/5/20/40/41/60
records, aliases, rebinding, changing identities, removal, new watches, nested
updates, invalid observers, swallowed payload mutations, unstable reference
reads, CLEU ordering, geometry and cooldown pass boundaries. The simulated
60-row workload measures fewer GUID queries and fewer full row updates.
No in-game speedup or raid acceptance is claimed. Validate with Lua Lab
baseline and candidate sessions under the same workload, then run verify
separately. No display import is required.

## RC7 frame work

A direction read seeds only the existing display entry for the same
player and target with a newer stable sample and original readers.
The following display lookup still validates identity, visibility,
time and reader identity. Range bounds and Power values remain live
every frame. Event-only updates would risk stale form, vehicle, raid
marker, position and role observations. Spell cost changes stay event
driven. Stock Power resolves specialization and role together. One
derived player NPC ID string is cached by the current GUID.

Meters declaring loopMetrics receive distance_seed, power_quiet and
range_quiet. Quiet frames skip empty activation after a full trigger
check and still validate or repair a cost overlay. On sampled cache
hits with rangePairs, range_pair compares a copied record (A) with
direct scalar extraction (B). WA checks distance3D, kind and sampleTime
after timing (range_ok, range_error, range_diff). Neither callback reads
a unit or mutates a state. Sampled range phase totals include this
diagnostic overhead. These timings do not benchmark LibRangeCheck.

Single %p and %N.p timed text retain live progress and subsecond
precision. Guarded floor/ceil reuse applies through 60 seconds with
the configured threshold and stock marker handling. Verify current
CENTER icon and CENTER/INNER_CENTER bar geometry on each tick.

## RC9 Range Check

The trigger always reads legacy hitbox bounds. When rangeDetail and phaseSample
are enabled, range_bounds times that read, range_display times the protected
lookup, and range_replay times the optional independent conversion comparison
on a scalar cache hit. The enclosing range phase includes measurement costs.
The replay callbacks only convert the validated input. They may be repeated
without host API reads. The copy and direct results are checked after timing.

distance_pending counts cold direction seeds, distance_seed updates an existing
matching target entry, and distance_reverse counts a validated use of the
one-shot display position pair. This last pair is private transient data for
the current target. The direction reader consumes it only on the same clock
tick when both current positions, maps and identities still match. A change
requires two fresh position pairs. Both heading reads remain mandatory.
Failure invalidates the target display entry except for unsupported geometry.
The display-only 100 ms window never authorizes stale orientation. No paired
sample, report, saved variable or public result includes raw coordinates.

## RC10

range_bounds still times one live call. The stock path goes straight to
LibRangeCheck and the public override path calls the replacement. The
private RangeState helper returns live bounds followed by optional display
fields. A missing native reader does not disable bounds. Power reuses the
class read in the current evaluation only. Fixed CLEU and FRAME_UPDATE
profiling labels retain the existing scopes. Ready stock single-trigger
Cooldown Progress (Spell) icon %p labels may release FrameTick after a
confirmed empty 0/0 state. Update remains subscribed to resume on change.

## RC11

The optional controllerDetail session accepts the current controller's
WrathControllerProbe(route, cause, 22) through a fixed allowlist. The
controller_v22 count covers fast and refresh frame decisions. A broadcast
can also come from events. Do not equate broadcasts or direction samples
with frame counts. Route reports are diagnostic and never govern a trigger.
TextState(uid, kind) reports active, zero, paused, hidden or unknown for
supported progress labels on updates, sampled ticks and explicit hides.

With auraDetail, aura_seed and aura_rebuild are nested in read. A seed is a
first read without retryAt. All subsequent full reads, including retries,
are rebuilds. aura_delta is nested in apply. Do not sum parent and child
times. Failed protected calls also close the corresponding scope.

The stock Power path resolves the private helper table once per evaluation.
Current and maximum resource still come from live calls even for the same
unit at the same timestamp. Spell cost follows its existing explicit events.
A second trigger can observe different resources in the same frame.
The hitbox checker likewise remains live. The offline range fixture executes
the bundled spell, minimum-range, item and interaction checkers with mock
host responses. Shared library replacements can differ in game. A short CLEU
without a verifiable current callback remains unqualified. A latest-event
getter and matching timestamp alone cannot reconstruct missing context.

## RC12

controllerIdle adds revision 23. controller_idle is a subset of controller_fast
when the controller reports no_target. Older observers retain revision 22
and never receive revision 23 counters. No inferred revision from broadcasts.

engineCompare sessions select engineBaseline for each live Range Check and
dynamic Power evaluation. engine_a and engine_b count these decisions, not
frames. The baseline uses the prior dynamic resource path and display lookup.
The candidate reads resource fields in one helper and skips display lookup
only when the stock bounds are both nil, the target no longer exists and
the original public readers remain installed. This still checks the hitbox.
A missing target discards any cached geometry before an immediate retarget.
Frame groups have different inputs, unlike same-value scalar replay.
Both groups use the same event scheduling and idle label changes.

A stock %p label can sleep after a confirmed empty ready spell, DK rune or
target no-match sentinel. The bound trigger must agree with the active
source. Update, sibling labels and custom text remain independent.

## RC13

positionDetail counts real target-related UnitPosition attempts in
pos_direction and pos_display. Within a synchronous FRAME_UPDATE dispatch,
pos_forward means direction then validated display, pos_reverse the
opposite order. Counts refer to successful matches, not all calls.
pos_seed counts scoped fresh native target display reads. pos_hit counts
ordinary target display cache hits. pos_changed counts coordinate or map
mismatches requiring fresh validation. Neither time nor GUID alone confirms
the pose. The normal display-only TTL remains below 100 ms. Direction
always reads the current positions and facing. Hitbox checks stay separate.
A second dispatch retires the first raw pair. On an unhandled frame error
the protected dispatch retires the scope before propagating the error.

controller24 enables the revision 24 route counters, including controller_v24
and the existing controller_idle subset. Earlier meters do not receive
unknown keys. Power and Range remain on the existing alternating experiment.
The position safeguards apply in both groups.

## RC14 cross-class observations

The player Power fast path only memoizes the last three talent sums, with
LibGroupTalents 57 still supplying every initial result. It checks the
active tree strings, GUID, class and readers on reuse. Missing stock data,
other units and changed providers continue through ordinary readers. No
vendor file or global method changes. Resource values, role, target marks
and range bounds remain live even when two events have the same timestamp.

row_fast now times a stamp-only update for fully matched rows. Changed rows
perform the full update on both sides. The isolated test keeps ownership
validation and setup outside both calls. fast_live counts only rows whose
stamp advanced after field, owner and identity checks. An old index,
watch change, same-tick mutation or tooltip prevents the shortcut.

For a queued event, payload values and exact vararg count share one table.
Nested dispatch remains deferred. Cooldown timestamps are per spell, never
reused across spells. Ready, paused, GCD and charge events remain separate.
The CD and rune counters still measure physical reads, not clock savings.
