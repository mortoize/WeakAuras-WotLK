# Explicit addon measurement · WeakAuras

Load order is WrathClassicAPI.lua, BuffTrigger2.lua, GenericTrigger.lua. No added
event listener, timer, saved setting or global replacement. The fork reads
MortoizeLabMeter during active Lua Lab v1 sessions. Missing, incomplete or
invalid observers do not enable the experiment. Observer calls use pcall.
The meter receives fixed keys and amounts or its own timing tokens. No source
names, identifiers, positions, aura content or event arguments are exported.

## Scopes and counters

The four timing scopes are read, apply, project and cleu. A duration is only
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
