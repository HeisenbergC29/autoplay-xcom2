# Strzał z tego samego pola w cel ciosu z dojściem

[Zadanie #454](https://github.com/HeisenbergC29/autoplay-xcom2/issues/454) obejmuje zachowanie alternatywy z bieżącej decyzji ostatniego żołnierza. Zmiana wyboru rozkazu należy do części 4B2.

## Przypadek kontrolny

Na [v130](https://github.com/HeisenbergC29/autoplay-xcom2/commit/d094164303e02de5cd6f32c23bbd2e460274b9ad) sprawdzono skan `ChooseAction` w adapterze z zadanymi ocenami i drogą. Widać dwóch przeciwników. W walce rutynowa polityka przeładowania jest wyłączona.

| Zdolność | Cel | Ocena planera | Oszacowanie eliminacji |
| --- | --- | ---: | ---: |
| 120, strzał z miejsca | 10 | 61 | 0,88 |
| 120, strzał z miejsca | 11 | 64 | 0,95 |
| 140, cios z dojściem | 10 | 65 | 1,00 |

W obu kolejnościach zdolności i obu kolejnościach celów strzału wygrywa 140 na cel 10. Wewnętrzne porównanie dla Stasis wskazuje 11. Żaden wynik skanu przekazywany ostatniemu żołnierzowi nie zachowuje 120 na cel 10. Potrzebny jest indeks 0 lub 1 z oryginalnej oferty, zależnie od kolejności celów.

## Co zachowuje v131

W WOTC `X2GameRuleset.uc` definiuje identyfikator zdolności i tablicę celów w `AvailableAction`. Obiekt `GameRulesCache_Unit` wiąże oferty z jednostką i indeksem historii. W `X2TacticalGameRuleset.uc` metoda `GetGameRulesCache_Unit` odświeża ten indeks przy przebudowie danych. Indeks celu ma znaczenie tylko dla konkretnej oferty w tej decyzji.

1. Kontroler tworzy [APX_StandingShot](../AutoplayXCom2/Src/AutoplayXCom2/Classes/APX_StandingShot.uc) dla ostatniego żołnierza przy 1–8 widocznych zagrożeniach. Ten obiekt działa także po wyłączeniu rejestratora. Sprawdza zgodność właściciela, numer historii i tożsamość stanu gry.
2. W jednym skanie `ChooseAction` porównanie dla Stasis nadal zbiera najlepszy strzał ze wszystkich celów. Równolegle zapisujemy najlepszy bezpośredni strzał z bieżącego pola na każdego z najwyżej ośmiu różnych przeciwników. Uwzględniamy warunki `IsStasisComparisonShot`, brak dodatkowych celów i limit `CanUseAction`. Przy remisie zostaje pierwsza dopuszczona oferta. Dziewiąty odrębny cel unieważnia zbiór do końca skanu.
3. Gdy wygrywa cios wymagający dojścia, zachowujemy wyłącznie strzał na jego cel. Tablica tymczasowa jest zwalniana również przy innym wyniku. `APX_LastSoldier` otrzymuje dane tylko przy ponownej zgodności żołnierza, zdolności ciosu, indeksu, celu i historii. Nie ma ponownej wyceny, obliczeń drogi ani symulowania wyników losowych.

W istniejącym wpisie `last_soldier` dla porównania wręcz pola `unit` i `target` dotyczą obu ataków. Opcjonalne pola strzału przedstawiają wynik skanu.

| Pole | Znaczenie |
| --- | --- |
| `standing_ability` | Identyfikator konkretnej zdolności strzału |
| `standing_index` | Indeks celu liczony od zera w tej ofercie |
| `standing_history` | Indeks historii skanu |
| `standing_score_before_opening` | Ocena planera po korektach ataku, przed korektą otwarcia w kontrolerze |
| `standing_kill_estimate` | Istniejące oszacowanie `KillChance` w zakresie 0–1 |

Brak pól nie dowodzi braku dostępnego strzału. Przykładowo porównanie może się zatrzymać na wcześniejszej kontroli trasy. W części 4B2 trzeba będzie odnaleźć aktualną ofertę, ponownie sprawdzić jej legalność, koszt, skutki i historię oraz uwzględnić korektę otwarcia tylko raz. W v131 te pola nie zmieniają rozkazu.

## Sprawdzenie na danych kontrolowanych

[Testy #454](../tests/test_standing_shot_v131.py) wykonują fragmenty kodu UnrealScript przez adaptery Pythona. Dla tabeli wejściowej kontroler zachowuje identyfikator 120, cel 10, właściwy indeks 0 lub 1, ocenę 61 i oszacowanie 0,88. Zwycięzca i porównanie dla Stasis pozostają takie jak w v130. W wariancie #452 z dwoma napastnikami po dobiciu nadal wygrywa odwrót.

Osobno porównano wersje skanu z v130 i v131 w 192 parach prób. Zmieniano kolejność strzału, ciosu i Stasis, kolejność celów, ocenę ciosu, obecność obserwatora i ustawienie rutynowego przeładowania. Obie klasyfikacje, dane Stasis oraz liczby wywołań oceny ataków i kontroli drogi były zgodne. Oferta na cel zwycięskiego ciosu została zachowana w 72 wariantach. W pozostałych 120 wygrała inna akcja. Oceny ataku i drogi były zadane w adapterze.

## Scenariusz do zbiorczej próby

W Blast from the Past na Dowódcy, gdy pozostanie jeden zdolny do walki żołnierz, sprawdzić sytuację z załadowaną bronią, możliwością ciosu wymagającego dojścia i dostępnym strzałem w tego samego widocznego przeciwnika. Drugi widoczny przeciwnik może mieć wyżej oceniony strzał. Porównać ofertę, cel i indeks z wpisem ostatniego żołnierza. Sprawdzić również wariant z odwrotem z #452.

Kompilacja Windows WOTC i gra **NOT RUN**.
