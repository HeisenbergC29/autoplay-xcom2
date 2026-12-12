# Odejście jedynego sojusznika z obszaru

[Zadanie #368](https://github.com/HeisenbergC29/autoplay-xcom2/issues/368) wprowadza w `mission-report-v93` porównanie kolejności dwóch akcji. Przykład z testu ma zwykłą akcję wartą 25, ruch wart 20 i możliwy efekt obszarowy wart 38. Ruch wygrywa porównanie wynikiem 39. Do wykonania trafia sam ruch z oceną 20. Po nim wybór zaczyna się od nowa.

## Podstawa w SDK WOTC

Ścieżki dotyczą `XComGame/Classes`.

- `XComGameState_Ability.uc` w `GatherAdditionalAbilityTargetsForLocation` (od wiersza 412) usuwa cele niespełniające `CheckMultiTargetConditions`. W `X2Condition_AbilitySourceWeapon.uc` od wiersza 65 wynik zależy m.in. od `CheckGrenadeFriendlyFire` i `bFriendlyFire`. Przykładowo `X2Item_DefaultGrenades.CreateFlashbangGrenade` wyłącza friendly fire. Sama lista po filtrowaniu nie wystarcza do sprawdzenia całego obszaru. Zachowujemy również dotychczasowy konserwatywny margines dla granatu błyskowego.
- `XComGameState_Unit.uc` w wierszu 352 deklaruje natywne `GetVisibilityForLocation`. Dla końca drogi odczytujemy wszystkie zwrócone pola. Wymagamy pola bazowego, poprawnych współrzędnych, braku przecięcia z `GetValidTilesForLocation` i odległości w poziomie ściśle większej niż promień z zapasem. Nie zmieniamy położenia jednostki w historii.
- `XComGameState_Ability.CanActivateAbility` (od wiersza 111) przy domyślnych argumentach wywołuje `m_Template.CanAfford`. Wykonawca akcji musi mieć AP i nadal dysponować własną dostępną akcją. Osobno sprawdzamy AP ruchu blokującego, początek trasy i koszt dojścia z aktualnej pamięci pól osiągalnych.

## Kiedy zmienia się kolejność

1. Po obliczeniu trajektorii `APX_AreaAttackPlanner` zachowuje na czas jednej decyzji najwyżej sześć różnych propozycji odrzuconych przez położenie własnego żołnierza. Każda zawiera wykonawcę, blokującego, identyfikator zdolności, rzeczywisty punkt upadku z podglądu i powód. Zakres obejmuje już obsługiwane ofensywne rzuty i wystrzelenia granatów. Nie obejmuje wabika.
2. Pierwsze odrzucenie nie dowodzi pojedynczej przeszkody. Dodatkowe wywołanie `BlastIsSafe` kontynuuje sprawdzanie po napotkaniu wskazanej jednostki i zawsze zwraca fałsz. Jedynie oddzielny wynik `bSoleConflict` pozwala rozważyć ruch. Weryfikujemy obiekty przed filtrowaniem, zajęte pola, chronione cele, obiekty interaktywne i niebezpieczne otoczenie. Powtórzenie tej samej jednostki jest dopuszczalne. Nieznana geometria blokującego i kolejna przeszkoda kończą ocenę.
3. `APX_AidTiming` przechowuje już sprawdzone zwykłe drogi walki. `APX_AreaExit` pobiera kopię drogi żołnierza i ponownie wymaga legalnego ruchu za 1 AP. Sprawdza pola trasy przez `CheckTimedObjectPath`, zagrożenia otoczenia z [#366](experiment-366-blast-bounds.pl.md) oraz ryzyko od widocznych zagrożeń. Każdy krok ma najwyżej ryzyko początkowe, a koniec musi mieć mniejsze. Brak drogi, brak poprawy lub wyczerpanie budżetu oznaczają pozostawienie zwykłego wyboru.
4. Porównanie następuje po rozpatrzeniu drużyny. Może odroczyć zwykły atak, Overwatch lub Hunker Down jednego z obu uczestników. Przeszkodą są m.in. presja czasu, pilne leczenie, ratowanie cywilów, przygotowanie zasadzki, gotowy cel misji, obserwowane opóźnione zagrożenie albo widoczna reakcja władcy. Zmiana historii lub przebudowa świata podczas kontroli unieważnia propozycję.
5. Przy aktualnych celach i zwykłych zasadach oceny zasobów wartość obszaru musi przekroczyć ocenę zwycięzcy. Również suma oceny ruchu i połowy oceny obszaru (premia do 30) musi ją przekroczyć. To heurystyka kolejności. Premia znika przed końcowym porównaniem awaryjnym. Nie rezerwujemy żadnej akcji. Następna decyzja powtarza wykrywanie celów, trajektorię, wycenę i kontrolę obszaru. Przed ewentualnym wykonaniem ponownie obowiązuje `PrepareForActivation`.

Dodatkowe limity obejmują 16 widocznych przeciwników przy porównaniu, 128 akcji w pamięci wykonawcy, 32 pola trasy, 32 pola przewidywanego położenia, po 64 cele przed filtrowaniem i po nim, 128 wpisów historii stanów jednostek i obiektów, 256 pól obszaru i łącznie 512 wpisów z aktorami otoczenia. Wybór może pominąć korzystny wariant, zwłaszcza gdy pierwsze sześć propozycji wyczerpie limit lub dostępna trasa prowadzi gdzie indziej.

## Weryfikacja

`PYTHONPATH=tests python3 -m unittest test_area_exit_v93` uruchamia metody UC przetłumaczone przez adaptery testowe, fragment wyboru drużyny i przygotowanie kolejnej akcji. Testy kontrolują m.in. natywne odpowiedzi o trajektorii, ruchu i geometrii. Osobny test odczytuje SDK, jeśli ustawiono `APX_SDK_SOURCE_ROOT`. Warianty obejmują granat zadający obrażenia i błyskowy, ponowne odrzucenie już po ruchu oraz brak drugiej decyzji obszarowej przy zmianie celów.

### Powtarzalna próba Windows po integracji

Baza porównania to `9f7fce8943ab55393af5a6b53fad40142faf88a0` (v92). Dla nowej wersji zapisz SHA z [PR #369](https://github.com/HeisenbergC29/autoplay-xcom2/pull/369) lub SHA łącznej paczki z [#4](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4) i rzeczywisty znacznik raportu. Kompilacja WOTC i gra pozostają **NOT RUN**.

1. W WOTC z samym modem uruchom Legacy Operations → Blast from the Past → Gas Station na Commander. Użyj tego samego zapisu lub odtwórz ustawienie po ujawnieniu, bez aktywnego terminu. Wykonawca z dostępnym granatem ma w zasięgu dwóch widocznych przeciwników. Jeden sojusznik z AP stoi w obszarze lub marginesie i ma legalną krótką drogę do mniej eksponowanej pozycji poza obszarem.
2. Porównaj `grenade_scan`, opcjonalny `area_exit_review` (w tym `rejected`, `impact`, `sole`, `comparison`, obie oceny ryzyka) i niezależny zapis wyboru ruchu z `area_exit`. Kolejka diagnostyki ma limit. Sama kwalifikacja nie dowodzi wysłania ani wykonania ruchu. Potwierdź akceptację i końcową pozycję w historii. Sprawdź, czy kolejna decyzja ponownie analizuje stan.
3. Powtórz z drugim sojusznikiem, chronionym celem lub niebezpiecznym obiektem w strefie, po wydaniu AP albo z trasą kończącą się w strefie. Żaden z tych wariantów nie powinien uzasadniać ruchu dla tego punktu. Inny legalny wybór jest dopuszczalny.
4. W wariancie po odejściu zmień pozycję drugiego sojusznika przy wstrzymanym autoplay albo wykorzystaj zmianę widoczności. Po wznowieniu sprawdź, że poprzednie odrzucenie nie powoduje automatycznego rzutu. Brak odpowiedniej sytuacji oznacza brak pokrycia tej próby.
