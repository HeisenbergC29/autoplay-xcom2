# #562 · Gas Station · upadek, eksplozja i utrata przytomności

## Obserwacje na bazie v164

W dwóch sesjach Gas Station powtarzają się identyfikatory jednostek. Każdy pomiar należy do swojej sesji. H oznacza stan historii gry, Q kolejność zapisu.

| Sesja | H | Q | Jednostka | Obserwacja | Wartość efektu | HP | Tarcza |
| --- | --- | --- | --- | --- | --- | --- | --- |
| S3 v125 | 650 | 1626 | 63468 | Explosion | 6 | 1 → 0 | 0 → 0 |
| S3 v125 | 793 | 1880 | 63480 | Explosion | 6 | 5 → 0 | 0 → 0 |
| S3 v125 | 1410 | 3168 | 63474 | KnockoutSelf | — | 1 → 1 | 0 → 0 |
| S9 v141 | 550 | 1840 | 63480 | Kontekst upadku | 2 | 5 → 3 | 0 → 0 |
| S9 v141 | 692 | 2169 | 63474 | Explosion | 6 | 1 → 1 | 0 → 0 |
| S9 v141 | 695 | 2170 | 63474 | KnockoutSelf | — | 1 → 1 | 0 → 0 |

W S9 pudło ScythingClaws w H549 nie wskazuje sprawcy upadku, a trafienie w H565 odbiera osobno 3 HP. We wszystkich trzech eksplozjach obiekt i inicjator pozostają nieustaleni. W H692 ślad radialny jest niejednoznaczny. W obu sesjach 63474 jest żywy, nieprzytomny i nie wykrwawia się po KnockoutSelf. W S3 wcześniej zarejestrowano truciznę w H1408, w S9 eksplozję w H692. Kolejność nie dowodzi związku przyczynowego.

## Źródła

- WOTC SDK, XComGameStateContext_Falling.uc, wiersze 64, 91 i 104. Obrażenia może otrzymać także jednostka, na którą spadła inna. Kontekst nie określa roli ofiary.
- WOTC SDK, X2Ability_DefaultAbilitySet.uc, AddKnockoutSelfAbility od wiersza 3318. Szablon wskazuje samego wykonawcę i nakłada efekt nieprzytomności.
- APX_MissionRecorder.uc, NativeDamageTypes od 2290, rozpoznanie kontekstu od 2937 i ObservedTargetHealthFields od 3307. Zapis rozdziela typy obrażeń, kwotę efektu i zdrowie w sąsiednich stanach historii.

## Interpretacja raportu

Analizator rozszerza istniejące wpisy w `unattributed_damage`. Klucz trafienia identyfikuje historię, cel i indeks wyniku w danej sesji.

- `damage_context` zachowuje falling lub area_damage. `damage_type=Explosion` wymaga pełnej jawnej listy z dokładnie takim elementem, przy porównaniu bez względu na wielkość liter. NonFlammableExplosion jest innym typem. Pozostają dotychczasowe przesłanki dotyczące obiektu i inicjatora.
- `native_hp_damage` i `native_shield_absorbed` opisują wynik mechaniki. Osobne pary wartości przed i po pokazują rzeczywiste zmiany HP i osłony. Brak jednej pary pozostawia jej stratę nieznaną. `incapacitated_after` wymaga zgodnego pomiaru dla żyjącej jednostki w tej historii.
- `self_knockouts` zawiera samodzielne wyniki KnockoutSelf. Wymagamy zakończonego trafienia w siebie, żywego, nieprzytomnego i niewykrwawiającego się celu po akcji oraz niezmienionych dodatnich HP i niezmienionej tarczy. Pomijamy sprzeczne wyniki oraz równoczesny zapis obrażeń lub utraty HP tej jednostki. Ten wpis nie dodaje strat ani nie określa, co uruchomiło zdolność.
- Każde potwierdzenie pochodzi z własnego zapisu. Brak wcześniejszego fragmentu logu nie wyklucza późniejszego kompletnego wyniku. Luka w wymaganej parze stanów historii lub konflikt kopii tej samej sekwencji wyklucza dodatkowe potwierdzenie dla spornej historii. Przy różnych numerach sekwencji i tym samym kluczu sprzeczne typy wykluczają rozpoznanie eksplozji, zachowujemy zgodne pomiary. Kopie nie mnożą wpisów.

## Porównanie i dalsza próba

W porównaniu czterech logów z bazą `813c11e3648f2b05ef0e230f8d90e6c8ceccc751` sprawdzono 9 sesji i 676 decyzji. Jedynie w dwóch sesjach zmienił się raport. W JSON przybyły pola kontekstu dla czterech kluczy z tabeli, typu Explosion dla trzech eksplozji i stanu incapacitated_after=False dla H550 oraz H692. W każdej z tych dwóch sesji przybył jeden wynik KnockoutSelf. W tekście rozszerzono cztery wiersze obrażeń i dodano dwa wiersze utraty przytomności. Pozostałe wartości, w tym 20 HP strat XCOM w S3 i 24 w S9 oraz oba rozliczenia Pinions w S7, pozostały identyczne.

Testy w `tests/test_gas_station_damage.py` używają syntetycznych danych. Obejmują odczyt ZIP z kopią zapasową, tekst i JSON. Kod gry oraz rejestrator pozostają na v164. **Windows WOTC i gra · NOT RUN** do [próby zbiorczej](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8074535794). Jeśli pojawi się upadek, wybuch przy niskim HP lub utrata przytomności, zachować log od początku misji. Porównać osobno klucze trafień, wartość efektu, zdrowie, tarczę i stan po rozliczeniu zdolności z obserwacjami gry. Brak takiego zdarzenia pozostawia daną ścieżkę bez potwierdzenia w grze.
