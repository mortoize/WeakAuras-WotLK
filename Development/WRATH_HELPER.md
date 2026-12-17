# Közös WrathAPI helper – első WA-integráció

A `LibMortoizeWrathAPI-1.0` API1/minor2 a valódi CLEU-callback normalizálását és skalár GUID-guardokat szolgáltatja. Ebben a körben nincs közös aura-cache, frame, eseményrouter, timer vagy SavedVariables. Az aura-cache, trigger/state/clone, tooltip, sandbox és privát timer adatgazdája továbbra a WA. A kanonikus `ADDON_ARCHITECTURE.json` additív runtime-szerződésére építünk; nincs azonos termékverzióra vonatkozó követelmény.

Az öt változatlan beágyazott payload pinje `Development/wrath-helper-lock.json`: forráscommit `15905be1be891756861607235b7cf7ac5bd936b6`, saját MIT library és változatlan LibStub2 bootstrap/licenc. A release manifest minden fájlt allowlistel és SHA256-tal fagyaszt. Az XML az `embeds.xml` részeként, az Init és a `WrathClassicAPI.lua` előtt töltődik be. Magasabb kompatibilis LibStub minor más beágyazó addontól is használható; a WA-fallback önálló marad.

## Callback és fallback

A helyi `Private.GetCombatLogEventInfo` csak a valódi ingressben hívja a libraryt. Legalább nyolc megkapott legacy mező szükséges. A library a natív 11 mezős fejlécet a teljes callbackkel összeveti; megfelelő eredményből ugyanazt a nyolcmezős fejlécet és teljes payloadot adja. A WA határ az arity-t és azonosságot is ellenőrzi. Library-lookup, szerződés, metódus, dobott hiba vagy üres/sérült/stale eredmény esetén a teljes supplied tuple pontosan egyszer marad meg, belső és trailing nil értékekkel.

**Native-only és rövidebb ingress: ismeretlen, nulla visszatérőértékkel.** A régi jelölt 26 minimumsémás native-only elfogadása itt szándékosan megszűnik: a jó payloadalak nem bizonyítja a natív registry és az aktuális callback azonosságát. Hiányos helper sem nyithatja vissza a régi utat. Két egyenlő valódi callback két hit marad, reentrant belső callback nem cserélheti a külső supplied payloadját. Queued/custom esemény nem olvassa újra a natív registryt.

Egészséges librarynél a szerződés metadata-vizsgálata nem ismétlődik minden eseményben. LibStub/lookup/minor csere újraköt, sikertelen lookup vagy partial contract pedig újraellenőrizhető; azonos minor alatti in-place javítás és átmeneti hiba után is helyreállhat. Nincs timestamp- vagy frame-cache.

A stateless `GetCapability("combatlog")` minden callbackben követi a provider jelenlétét. `available/legacy`, hiányzó vagy hibás capability esetén közvetlenül a supplied tuple tér vissza: nincs WA eredménytábla vagy mezőnkénti compare. A 200/2000/10000 eseményes actual consumer próba ezt munkaszámmal ellenőrzi; ez nem natív CPU-/FPS-mérés. Natív provider esetén marad a teljes védett boundary.

Új raw library/capture export nem kerül a public/FakeWeakAuras vagy AuraEnvOverrides táblákba. A korábbi általános sandbox `LibStub` hozzáférés változatlan; közvetlen libraryhíváskor is zárt a native-only context-gate. A skalár GUID-szolgáltatás további fogyasztói integrációja külön, célzott későbbi lépés.

## Pool és nameplate/TTS correctness

Az `ObjectPoolMixin` marker nem teljes capability. A fallback definíciók lokális, koherens családba kerültek; minden usable natív factory azonossága megmarad. Egy cold konstrukciós ellenőrzés megköveteli az Acquire/Release/ReleaseAll/GetNumActive metódusokat és az üres kezdőállapotot, frame-acquire vagy scripttelepítés nélkül. Hiány, rossz típus, throw vagy hibás eredmény esetén a régi factory kerül backfillre. A konstrukciós shape-ellenőrzés nem a teljes x64 natív viselkedés minősítése.

Actual frozen LibCustomGlow és DynamicGroup controlpoint-függvényeken Acquire→reset→Release→backlink cleanup→reuse út fut. A pinned32 valódi Lua poolreferenciával végzett kétmotoros helyi próba nyugtája `WRATH_REFERENCE_POOLS.json`; ez UI-modell, nem a jelen x64 kliens elfogadása. LibGetFrame és a korábbi vendor byte-ok változatlanok.

A nameplate és TTS capability külön boolean függvény lett. A korábbi `IsAwesomeEnabled` 2/1/false ABI megmarad, de nem irányítja a belső feature-ágakat. Az eseménypár regisztrációja atomi: részleges hiba után a saját regisztrációk törlődnek. Ez regisztrálhatóság, nem dispatch-bizonyíték. Getterhiány invalidál; azonos getter visszatérése újraellenőrizhető. Új dispatcher azonos getter mellett korábbi regisztrációs hibából is felépülhet. Natív getterhiba vagy sérült/scalar frame helyett a host a régi névalapú keresésre tér vissza, frozen LibGetFrame-módosítás nélkül.

## Ellenőrzés és korlát

`test_wrath_capabilities.py` és `test_wrath_shared_helper.py` mindkét Lua-motoron, tényleges TOC/XML-sorrenddel és valódi runtime-függvényekkel fut. A teljes kiadó-CI ezeket a tényleges ZIP-ből olvasott runtime-on megismétli. Red-control visszahozza a régi pool-marker, TTS/nameplate-coupling és rövid/native-only kontextushibát.

A shared bridge védelmének is van költsége: getter, két szint validálás és owned capture/return rekordok. Ez a kör correctness és közös alap, **nem FPS- vagy natív gyorsulási állítás**. A teljes aura/CLEU workload, consumer-előszűrés és a jelen x64 provider natív költsége külön elfogadási kapu. Saját master merge, Release és telepítés ebben a körben nem történt.


A minor2 új aura-metódusait a külön dokumentált, alapértelmezésben kikapcsolt DoT-pilot fogyasztja. A runtime API1-szerződésre és konkrét metódusokra épít, nem pontos minor-egyezésre. A natív provider és a tényleges callback/full-workload minősítés külön marad. Részletek: [WRATH_BACKLOG.md](WRATH_BACKLOG.md).
