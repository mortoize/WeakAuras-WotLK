# WeakAuras-WotLK 2027.01.02-Mortoize-RC15

Check live icon and bar anchors before repeating layout on text ticks. Reapply positioning after external changes or frame reuse.

## 2027.01.02-Mortoize-RC14

Player Power can reuse the three talent sums for an identical active build
in LibGroupTalents 57. Live resources, role, class, talent strings and
hitbox checks are still read. Range and direction validate both identities
without temporary identity records. Stable player aura rows advance their
scan time after validation. The event queue now uses one table per message.

Spell cooldown projections share one clock sample per spell. Rune and item
timers fetch the clock only for scheduling. Empty stock progress labels
still check text and anchors. Live combat and frame cost remain to be tested.

# WeakAuras-WotLK 2027.01.02-Mortoize-RC13

Direction and display distance now validate the same player and target
positions in either order during frame dispatch. Each stable cold pair uses
six live position reads. Direction-first adds two checks to catch movement
within the same clock tick. Display-first avoids duplicate identity work.
Hitbox checks, facing, and classic fallback remain live.

Throttled frame triggers can defer environment activation. Quiet Power
overlays keep their output checks while sharing profiling context. Lua Lab
can observe both call orders and Controller 24, 23 and 22. Timings and raid
behavior still require in-game measurement.

# WeakAuras-WotLK 2027.01.02-Mortoize-RC12

Range Check clears cached target geometry when both bounds are missing and
the target is gone. Hitbox checks stay live every frame. Dynamic Power reads
name, primary type, value and capacity together. Event dispatch avoids
unneeded throttle and delay lookups. Confirmed idle stock spell, rune and
target aura labels can wait for state updates. Custom labels keep running.

Lua Lab can observe Controller 22 and 23 and alternate baseline and candidate
evaluations. No trigger or API request is replayed to time a second path.
Actual frame cost and raid behavior remain to be tested in game.

# WeakAuras-WotLK 2027.01.02-Mortoize-RC11

Stock Power triggers read current and maximum values together on every
evaluation. There is no frame cache for these values. Standard whole-second
timers can reuse validated minute labels up to 24 hours. Updates invalidate
the label and the timer is still read every tick.

Opt-in Lua Lab support adds controller path counters, text state samples and
separate timings for initial aura reads, delta application and later reads.
Legacy hitbox checks and combat log callback behavior are unchanged. Recheck
timing and combat behavior in game. Optional controller attribution requires
a matching aura and meter.

# WeakAuras-WotLK 2027.01.02-Mortoize-RC10

Range Check resolves live hitbox bounds and optional display geometry in a
single helper. Legacy bounds still decide every threshold on every frame.
Power shares a class lookup with specialization for the stock provider.
Combat log and frame event dispatch reuse fixed profiler labels.

Ready single-spell icons can stop ticking their stock %p label once cleared.
A state update resumes the timer. Custom templates and charge tracking retain
their existing updates. No aura reimport or new client API is required.
Live timing and raid effects still need in-game measurement.

# WeakAuras-WotLK 2027.01.02-Mortoize-RC9

Target direction and display distance can share validated native geometry
in either call order. The reverse path requires the exact same clock tick,
matching identities, maps and fresh positions. Body facing and legacy
hitbox checks remain live. Old clients retain their original range rules.

Hidden SubText labels release update subscriptions and refresh on show.
Numeric timers can skip stock marker expansion. Custom handlers stay live.
Lua Lab can separate range bounds, scalar display lookup and diagnostic
replay. Actual frame time and raid behavior remain to be tested in game.

# WeakAuras-WotLK 2027.01.02-Mortoize-RC8

Keep the display ID on unchanged Power frames so sampled spell cost
overlays are attributed to the correct aura and any overlay error is
reported to its owner. No change to saved displays or trigger semantics.

# WeakAuras-WotLK 2027.01.02-Mortoize-RC7

Range Check can reuse a validated distance from a fresh target direction
sample. LibRangeCheck still evaluates hitbox bounds every frame. Power
reads the talent tree once for specialization and role with the stock
provider, retaining live power, class, marker, unit and cost checks.
Unchanged player Power and Range states skip redundant activation work.

Rune countdowns can reuse whole seconds for both %p and %N.p. Decimal
updates below the threshold and custom formatters retain their original
behavior. Standard centered icon text now checks live geometry before
reusing anchors. No saved display migration is required.

Lua Lab can compare two ways to extract the same range fields. The
automated checks do not establish native frame rate or raid performance.

# WeakAuras-WotLK 2027.01.02-Mortoize-RC6

SubText reuses exact whole-second countdown output and checks live center
anchors on standard aura bars. Timer values and hitbox bounds are still
read on every eligible tick. Power skips redundant queries for fixed types
and the player name helper avoids a duplicate read. Native distance identity
checks use scalar values. Lua Lab can sample seven individual phases.
No saved display changes or imports are required for these engine updates.
In-game performance remains to be measured.

# WeakAuras-WotLK 2027.01.02-Mortoize-RC5

Complete legacy combat-log callbacks now pass directly to interested triggers.
Stable player rows can reuse player facts during a single projection. Built-in
Power and Range Check keep their frame updates. Power validates the existing
cost overlay and refreshes on display-power changes. Range Check reads scalar
distance fields from the existing cache and preserves the legacy hitbox test.
SubText avoids repeated identical tick writes while keeping formatting and
anchoring active. No display import is required for these engine changes.
Native frame times and raid results need separate in-game measurement.

# WeakAuras-WotLK 2027.01.02-Mortoize-RC4

Explicit Lua Lab profile sessions distinguish custom and built-in trigger work,
frame updates, combat log dispatch, custom text, actions and region ticks.
Two isolated comparisons measure player aura updates and the native combat
log getter. Live decisions stay on the original baseline. No display imports
or profile settings are required. Offline checks do not establish native timings.

# WeakAuras-WotLK 2027.01.02-Mortoize-RC3

Lua Lab can time the original and candidate row update on two private copies
of the same input. The candidate can reuse player facts for changed rows.
Separate timings cover combat-log filtering, normalization, cooldown, charge
and rune reads. Both mixed aura event orders can hide additional changes,
so the authoritative full read remains mandatory. This release adds no display
import or saved setting. Offline checks do not establish native timings.

# WeakAuras-WotLK 2027.01.02-Mortoize-RC2

Lua Lab verify sessions can compare both aura event orders against the mandatory
read before committing it. That read repairs any difference in one pass. Candidate
sessions skip redundant full invalidations and stable player rows with strict
ownership checks. All legacy notifications remain authoritative. No new settings,
display imports or changes to the unmetered path are required. Offline checks
do not establish native timings or raid performance.

# WeakAuras-WotLK 2027.01.02-Mortoize-RC1

Optional Lua Lab v1 measurements for aura dispatch, cooldowns, combat log and geometry.
Candidate mode limits repeated player aura projection. Verify mode compares snapshots
without a second trigger dispatch. No display imports or configuration changes required.
Offline results do not establish native timings or raid performance.

# WeakAuras-WotLK 2027.01.02-Mortoize

Stable WotLK 3.3.5a maintenance release. Includes the integrated compatibility and text region updates. The original upstream version, authors and credits are preserved.

# WeakAuras-WotLK 2026.12.18-Mortoize-RC1

Javítva a BuffTrigger2 natív aura-cache érvénytelenítése API-csere esetén. Korábban egy továbbra is teljesnek látszó, lecserélt C_UnitAuras namespace/getter mögött a régi instance-ID és auraadat maradhatott. A namespace, a három cache-getter, a unit-kötési függvények és a tooltip-provider cseréje új teljes snapshotot kér a már figyelt GUID/aliasoknak, az eredeti WA tickben.

A gyűjtés és delta alkalmazás rögzített providerrel fut, változáskor staged adat nem publikálható. A régi vagy olvasás közben lecserélődő providerhez tartozó tooltip elutasított. A hibás producer nem kerülhet újrapróbáló ciklusba: a meglévő retry/fallback kapu megmarad. API hiányában az eredeti legacy működés, változatlan API mellett a delta-frissítés és az idle scanmentes működés megmarad. Nincs új frame/timer, beállítás, auraimport, UID-, mentés- vagy wire-változás.

36 új Lua5.1/LuaJIT eset, köztük hat fordítható visszarontási kontroll motoronként, a teljes korábbi regresszió mellett. A meglévő hibás-visszatérőérték próbák stabil provider mögötti hibainjektálással őrzik eredeti fail-closed állításaikat; az API-csere ettől külön teljes újraolvasási út. Az offline próbák nem natív kliens-, raid- vagy FPS-elfogadás.

A beágyazott API1/minor2 helper és a befagyasztott vendor payloadok változatlanok. A Soulstone/sandbox RC7-javítás és minden korábbi kompatibilitási út megmarad. A felhasználó a szóló Buff/WA kipróbálás után elfogadta a javítást. Saját masterből ellenőrzött RC-kiadás; a party/raid, FPS és a mesterséges élő API-csere natív elfogadása ettől külön marad. Upstream PR nincs.
