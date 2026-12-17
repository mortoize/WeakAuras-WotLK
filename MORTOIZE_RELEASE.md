# WeakAuras-WotLK 2026.12.17-Mortoize-RC5

Közös LibMortoizeWrathAPI-1.0 API1/minor2, rögzített öt payload/SHA/licenc-forrás. A CLEU consumer-előszűrés a nyers teljes supplied fejlécből kerül az adapter elé; a teljes payload/nil-arity, érdeklődő filterek, spell PARRY és profile cleanup megmarad.

Szűk belső Spell/Item/Reputation/Addon-read adapterek és saját Tick SetColorTexture támogatás, hiány/részleges/hibás válasznál legacy működéssel. A stock globális tuple-k, mentések és wire változatlanok. A loadedOrLoading addon-guardot megőrizzük.

A friss aura/DoT-lekérdezés és raw-DEFLATE írás külön session opt-in pilot; alapból legacy. A tömörítés minden natív outputját a tényleges LibDeflate dekódoló ellenőrzi, és ennek költsége is része a még nem minősített teljes feladatnak. A legacy importdekódoló és a szerializáló/csatornakódolás megmarad.

Nincs automatikus benchmark, új közös állandó cache/frame/timer vagy játékművelet. A meglévő aura/GUID/alias/clone/tooltip, geometria, timer ABI, pool/nameplate/TTS javítások és upstream Model XYZ fix megmaradnak. Frozen vendor források a külön minor2 pin kivételével változatlanok. Natív render/combat/raid/terhelés külön kapu; nincs natív CPU/FPS állítás.

Ellenőrzött saját feature jelölt; nem publikált Release vagy telepítés.
