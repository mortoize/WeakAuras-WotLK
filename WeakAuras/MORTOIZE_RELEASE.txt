# WeakAuras-WotLK 2026.12.13-RC1

Mortoize RC maintenance release for original WoW 3.3.5a/build 12340/Interface 30300/Lua 5.1.

Includes the later own-default-branch fixes in Prototypes.lua, WeakAuras.lua and ImportExport.lua, preserving reviewed startup/progress/custom-metadata/runtime-property behavior.

Embeds all six files of mortoize/LibGetFrame wotlk-3.3.5a commit 5bb7bed5a629a7a1172c2f0b7ae48c2692a18597, package version 76-wotlk.2-RC1. Includes bounded sibling traversal and failed-scan recovery fixes. Genuine LibStub minor 76, original public API, callbacks and licenses are preserved. No modern upstream update, artificial minor increase or withdrawn scanner rewrite.

The 23 WeakAuras regressions pass against source and the actual extracted installer. All six maintained LibGetFrame regressions pass against the actual installer; its six embedded hashes match our standalone fork. Native raid/combat/render acceptance remains pending; this is an RC.

Upstream native addon versions and saved-data ownership are preserved. X-Mortoize-Release identifies the fork package. Install all listed addon folders with WoW closed and preserve WTF/SavedVariables. Publication does not install or launch the game. No upstream PR is created.

Addon folders: WeakAuras, WeakAurasArchive, WeakAurasModelPaths, WeakAurasOptions, WeakAurasStopMotion, WeakAurasTemplates.
