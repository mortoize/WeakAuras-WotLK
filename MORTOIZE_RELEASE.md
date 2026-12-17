# WeakAuras-WotLK 2026.12.17-Mortoize-RC7

Javítva a generált item-cooldown, item-ready, item-count és Combat Log ikon triggerek belső helperelérése. A hiányzó Private. előtag az importelőnézetben és a normál triggerfutáskor is ExecEnv=nil hibát okozott (például Warlock: CD: Demonic Soulstone). Az Item Count megjelenítési neve is ugyanazt a védett metadata-adaptert használja, így jogos natív cache miss után nem indít extra legacy lekérdezést.

Új regresszió: a tényleges prototípusok és ConstructFunction fordító kódját a tényleges beépített WA sandbox és function cache futtatja, mesterséges ExecEnv alias nélkül. Lua5.1/LuaJIT; OPTIONS és normál esemény, native/legacy/partial/fault/cache-miss/recovery, idegen globális ExecEnv és Spell nélküli SWING ág. Az aurák UID-je, importja és custom kódja nem változott; ehhez a motorjavításhoz új auraexport nem szükséges.

Közös LibMortoizeWrathAPI-1.0 API1/minor2, rögzített öt payload/SHA/licenc-forrás. A CLEU consumer-előszűrés a nyers teljes supplied fejlécből kerül az adapter elé; a teljes payload/nil-arity, érdeklődő filterek, spell PARRY és profile cleanup megmarad.

Szűk belső Spell/Item/Reputation/Addon-read adapterek és saját Tick SetColorTexture támogatás, hiány/részleges/hibás válasznál legacy működéssel. A stock globális tuple-k, mentések és wire változatlanok. A loadedOrLoading addon-guardot megőrizzük.

A friss aura/DoT-lekérdezés és raw-DEFLATE írás külön session opt-in pilot; alapból legacy. A tömörítés minden natív outputját a tényleges LibDeflate dekódoló ellenőrzi, és ennek költsége is része a még nem minősített teljes feladatnak. A legacy importdekódoló és a szerializáló/csatornakódolás megmarad.

Nincs automatikus benchmark, új közös állandó cache/frame/timer vagy játékművelet. A meglévő aura/GUID/alias/clone/tooltip, geometria, timer ABI, pool/nameplate/TTS javítások és upstream Model XYZ fix megmaradnak. Frozen vendor források a külön minor2 pin kivételével változatlanok. Natív render/combat/raid/terhelés külön kapu; nincs natív CPU/FPS állítás.

Saját fork RC motorjavítása. A kiadás és a játékba telepítés külön művelet; natív játékbeli, raid- és teljesítményelfogadást az offline tesztek nem igazolnak.
