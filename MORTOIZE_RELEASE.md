# WeakAuras-WotLK 2026.12.16-Mortoize-RC2

WrathClassicAPI mellett ellenőrzött natív aura/delta backend, GUID/alias kötés és native tooltip; API nélkül az eredeti legacy scan működik. Közös CLEU-belépő és teljes argumentumszámot megőrző eseményqueue. Védett target range/irány helper a saját aurákhoz. Timer rename/delete/function-container callback javítás; a privát frame scheduler dokumentált kompatibilitási kivételként megmarad.

Az egy hiányzó upstream72591b1 Model X/Y/Z javítás beolvasztva, saját módosítások és beágyazott könyvtárak megőrizve. Upstream PR/írás nincs.

Kétmotoros source és tényleges ZIP consumer-/review tesztek szükségesek. Natív játékbeli tooltip/render/raid/combat/terhelési elfogadás külön kapu, FPS-gyorsulást ez a jelölt nem állít. Saját feature jelölt, a kiadás és telepítés külön művelet.
