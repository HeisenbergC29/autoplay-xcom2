# Rezerwa raportu na obrażenia i zgony (#418, mission-report-v116)

W Cemetery i Trainyard w v111 pozostało odpowiednio 13 i 148 klatek historii po obcięciu szczegółów. Te liczby nie pozwalają ustalić liczby pominiętych trafień. Zmiana dotyczy nowych nagrań. Starsze raporty zachowują swoje wyniki.

## Granice jednego zapisu

`L` to dotychczasowe `MaxRecords` ograniczone do zakresu 100–100 000. Rezerwa wynosi `min(512, floor(L / 10))`. Wspólny początek raportu przyjmuje wszystkie rodzaje wpisów, w tym obrażenia. Po jego zapełnieniu tylko `unit_loss`, `damage_result`, `bleedout_death` i `damage_history_gap` mogą skorzystać z rezerwy.

| Limit L | Wspólny początek | Rezerwa | Maks. dodatkowych dowodów | Miejsce na pierwszą odmowę |
| ---: | ---: | ---: | ---: | ---: |
| 100 | 90 | 10 | 9 | 1 |
| 20 000 | 19 488 | 512 | 511 | 1 |

Domyślnie przeznaczamy 2,56% limitu na późne zdarzenia. To miejsce np. na 255 par obejmujących spadek HP i wynik trafienia oraz jeden dodatkowy wpis przed zgłoszeniem luki. Zgon z wykrwawienia, kilka trafień w jednej klatce lub brakujące klatki mogą zmienić te proporcje. Dla małych limitów zachowujemy co najmniej 90% miejsc na wspólny początek. To wybór budżetu, bez gwarancji kompletności misji.

- Przy pierwszym przekroczeniu progu pojawia się jeden `limit` z `detail_limit` i `damage_reserve`. Oceny, oferty, znaczniki i rewizje punktów nie zużywają rezerwy. Niepełna lista ofert v115 pozostaje niepełna.
- Ostatnie miejsce służy wyłącznie do zgłoszenia pierwszego odrzuconego dowodu przez `damage_history_gap` z `reason=damage_record_limit`, klatką `history` i rodzajem wpisu `omitted`. Od tego momentu odczyt obrażeń ustaje. `damage_reserve_exhausted` oznacza właśnie taką odmowę. Samo `details_truncated` sygnalizuje obcięcie szczegółów.
- Jak wcześniej, poza limitem pozostają po jednym komunikacie `limit`, końcowym `game_score` dla misji z punktacją Legacy i zamknięciu `end` albo `recording_context_lost`. Łącznie najwyżej `L + 3` wpisy. Wynik może pozostać nieznany.

## Odczyt i granice wiarygodności

Po sprawdzeniu misji i historii rejestrator porównuje sąsiednie stany własnych jednostek. Do odczytu wyników używa tych samych metod co przed obcięciem, z identyfikatorami klatki, celu i pozycji wyniku, rozdzieleniem tarczy i HP oraz maskowaniem źródła. Sama zbieżność czasu nie pozwala wskazać sprawcy. Nie zmieniamy oceny taktycznej, naliczania punktów ani uzgadniania zgonów w analizatorze.

`HistoryCursor` zostaje na ostatniej w pełni odczytanej klatce szczegółów. `history_pending` nadal obejmuje zaległe szczegóły nawet wtedy, gdy zapisano obrażenia. `ReconciledHistory` i `LastNativeDamageHistory` zabezpieczają odpowiednio przed powtórzeniem zmian HP oraz odczytanych wyników. Odczyt z powiadomienia, obserwacji i zamknięcia korzysta ze wspólnego stanu sesji. Zmiana historii zamyka dostęp do poprzedniej sesji.

Oba odczyty zachowują dotychczasowe ograniczenie `MaxHistoryFramesPerObserve` w zakresie 16–2048. Przejście na sam odczyt obrażeń w środku klatki zużywa pozostały budżet odczytu wyników. Dla długiej zaległości priorytet ma najnowsze okno. Powody `loss_frame_budget` i `native_frame_budget` oznaczają pominięty zakres odpowiednio dla zmian HP i wyników, a `loss_frame_missing` i `native_frame_missing` wskazują pierwszą niedostępną klatkę w oknie. Dwie luki dla tego samego zakresu opisują dwie warstwy odczytu. Nie da się na tej podstawie policzyć trafień.

## Próby automatyczne

`PYTHONPATH=tests python3 -m unittest -v test_damage_reserve_v116` wykonuje tłumaczone fragmenty UC, w tym zapis i obsługę powiadomień. Obiekty SDK są zastąpione kontrolowanymi danymi. Testy odczytu wykorzystują rzeczywisty analizator raportu ZIP.

- Dla `L=100` przerwanie listy ofert, śmiertelne trafienie i ponowne powiadomienie dają 94 wpisy. Po 90 wpisach są `limit`, jedna strata, jeden wynik i zamknięcie. Brak luki obrażeń, jedna zaległa klatka szczegółów, pokrycie częściowe.
- Po 90 wpisach i dziewięciu trafieniach w tarczę pierwsza odmowa daje lukę nr 101. Końcowy zapis punktów i zamknięcie mają numery 102 i 103. Raport nie dopisuje pominiętego zgonu.
- Dodatkowe przypadki obejmują dwa ubytki tej samej osoby, wykrwawienie, maskowanie źródła, przekroczenie limitu w środku klatki, brak klatki, zmianę historii, zamknięcie przy niedostępnym wyniku oraz zwykłą misję z zapasem.

## Scenariusz do zbiorczego testu Windows WOTC

Kompilacja i gra **NOT RUN**. Do łącznej próby Legacy Operations „Blast from the Past” użyć zaakceptowanego później pakietu i zapisać jego rewizję.

1. W długiej misji porównać zmiany HP, tarczy i zgony widoczne w grze po `limit` z `unit_loss`, `damage_result` i ewentualnym `bleedout_death`. Sprawdzić identyfikatory, maskowanie źródła i brak powtórzeń.
2. Przy zakończeniu sprawdzić wynik, pojedyncze zamknięcie, `history_pending`, `details_truncated` i `damage_reserve_exhausted`. Przy wyczerpaniu rezerwy odszukać jeden `damage_record_limit`.
3. Jeśli misja nie osiągnie którejś granicy, oznaczyć ten wariant jako niesprawdzony. Nie ma oddzielnej próby gracza dla #418.
