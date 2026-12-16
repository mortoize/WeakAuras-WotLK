# 2026.12.16-Mortoize-RC1 development candidate

WeakAuras: per-scan name/spell membership sets only when no user scan/tooltip callback can mutate filters. Mutable, small and metatable-backed filters retain the original path. No SavedVariables, trigger state, LibGetFrame or embedded library changes.

Lua5.1/LuaJIT checks; native client acceptance pending.
