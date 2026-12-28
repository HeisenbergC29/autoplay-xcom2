# #606 · Kompilacja v182 po #605

## Zgłoszenie i SDK

Właściciel przesłał dziennik budowania [paczki v182](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8162910915). Dwie lokalizacje odpowiadają źródłom `3fbe9081189a9f7871af80ad36072c90442a1521`. Pierwsza próba przerwana w analizie. Kompilator zwrócił trzy błędy, dwa unikatowe i zero ostrzeżeń.

- `APX_Controller.uc(7115)` · `Code space for MakeDecision overflowed by 819 bytes` wystąpiło dwa razy. Lokalizacja wypada przy zapisie odmowy użycia broni obszarowej. Usunięcie samego komunikatu pozostawiłoby rozbudowaną procedurę. Trzeba wydzielić etapy decyzji i zachować ich kolejność, budżety, przerwania i pojedynczą ścieżkę przekazania rozkazu.
- `APX_WeaponArea.uc(301)` · `CanSquadSeeLocation`, drugi argument, `Type mismatch in Out variable`. W SDK WOTC `X2TacticalVisibilityHelpers.uc` przyjmuje `const out TTile TestLocation`. Wyrażenie zwracające pole z `XComWorldData.GetTileCoordinatesFromPosition` należy zapisać do zmiennej typu `TTile`. Zachować warunek zasięgu wzroku oddziału i sprawdzać końcową pozycję obszaru.

Próby gry nie było. Bez nowego wyniku z Windows nie można podać wielkości skompilowanej funkcji ani stwierdzić powodzenia kolejnego budowania. Zakres zmian ograniczony do usunięcia przyczyn błędów i sprawdzenia regresji. Zasady taktyki i rewizja danych pozostają bez zmian.

## Zmiana

W `APX_Controller` wydzielono dwa odczyty celu grupy, koordynację wykonania i dziesięć kroków od sprawdzenia strzału po zapis wyniku. Skan zachowuje jednorazowe limity dla całego oddziału. Po rozstrzygnięciu kolejności `MakeDecision` przekazuje zwycięzcę, pozostałe limity i stan porównań do lokalnej struktury `DecisionDispatch`. Każdy krok dostaje tę samą strukturę przez referencję. Nie powstaje stan przechowywany pomiędzy wywołaniami. Zmiana ruchu w przygotowanie następuje przed rozdzieleniem ścieżek. Brak zgody na wysłanie kończy decyzję bez zlecenia. Odmowa silnika po wysłaniu zapisuje niepowodzenie i zatrzymuje automat. Tylko sukces aktualizuje pamięć przyjętych rozkazów i liczniki.

W `APX_WeaponArea.Evaluate` konwersja wektora następuje po wyznaczeniu końca obszaru i tylko przy włączonym ograniczeniu widoczności. Zmienna `EndpointTile` zachowuje typ wymagany w drugim parametrze. Kontrola odwołań sprawdza teraz tę pozycję we wszystkich klasach moda.

## Powtarzalna kontrola

- `python -m unittest discover -s tests -p "test_decision_dispatch.py" -v` sprawdza surowe ciała nowych funkcji. Próby z atrapami API obejmują zmianę historii, przekazanie danych, każdą odmowę na granicy metod, zmianę gałęzi po przygotowaniu i przejście przez ruch, akcję i obszar aż do rejestracji wyniku. Starsze próby fragmentów korzystają ze wspólnego czytnika `tests/decision_flow.py`, który przechodzi po rzeczywistych wywołaniach koordynatora. Sam czytnik `function_body` nadal zwraca ciało pojedynczej funkcji.
- `python -m unittest discover -s tests -p "test_kill_zone.py" -v` sprawdza m.in. odmowę przy utracie widoczności pola końcowego między wyceną a wysłaniem. `python -m unittest discover -s tests -p "test_source_checks.py" -v` obejmuje wzorzec z dziennika. Na źródłach sprzed poprawki nowa kontrola SDK wskazuje początek wywołania w wierszu 300, którego drugi argument był w wierszu 301.
- Porównanie lokalne względem `3fbe908` potwierdziło zachowanie kolejności instrukcji inicjalizacji, obu odczytów celu, skanu i ścieżki wysłania po uwzględnieniu aliasów pól oraz wyjść z metod. Liczba elementów składni `MakeDecision` według tej samej reguły testowej spadła z 19 759 do 14 764. Dla wcześniejszych źródeł `641ca5f` było to 16 138. Jest to sygnał ostrzegawczy w razie ponownego rozrostu funkcji. Wielkość kodu wynikowego nie jest proporcjonalna do tej liczby.

Pierwsza próba budowania v182 zakończyła się błędem. Kontrole poniżej dotyczą poprawionych źródeł.

## Kontrole

Lokalnie 3232 zaliczonych, 0 pominiętych, w tym 10 nowych prób kontrolera, widoczności i kontroli źródeł. Zestaw obejmuje również dotychczasowe próby od decyzji do odczytu ZIP. Odwołania SDK dla 72 klas i 31 nazw, git diff --check oraz odtworzenie 9 sesji i 676 wcześniejszych decyzji sprawdzone. Windows WOTC i gra pozostają do próby zbiorczej. Ponownie uruchomić tools/build.ps1, zachować .build/mod-make.log i przy udanej kompilacji przejść do jednej próby z docs/trial-v182.pl.md. Sprawdzić ruch, zwykłą akcję oraz KillZone lub broń ciężką z ograniczeniem widoczności końcowego pola.
