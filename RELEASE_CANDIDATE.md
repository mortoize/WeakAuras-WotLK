# Performance release candidate — 2026-12-08

Original WoW3.3.5a/build12340/Interface30300/Lua5.1 only. Local offline checks and manual controls cover the audited paths; raid alerts, disconnect prevention and combat reconnect acceptance remain open. No upstream PR is proposed by this branch.

Cooperatively initialize all configured auras; restore startup action readiness and boss-mod encounter context without replaying historical alerts. Preserve progress/custom-variable metadata while avoiding unnecessary transient UI lists. Add portable startup/progress/metadata regression CI. Bundle the already deployed frozen LibGetFrame minor76 /76-wotlk.1 (six original licensed files); do not restore the retired scanner variant.
