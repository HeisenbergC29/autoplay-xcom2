# #606 · Kompilacja v182 po #605

## Zgłoszenie i SDK

Właściciel przesłał dziennik budowania [paczki v182](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8162910915). Dwie lokalizacje odpowiadają źródłom `3fbe9081189a9f7871af80ad36072c90442a1521`. Pierwsza próba przerwana w analizie. Kompilator zwrócił trzy błędy, dwa unikatowe i zero ostrzeżeń.

- `APX_Controller.uc(7115)` · `Code space for MakeDecision overflowed by 819 bytes` wystąpiło dwa razy. Lokalizacja wypada przy zapisie odmowy użycia broni obszarowej. Usunięcie samego komunikatu pozostawiłoby rozbudowaną procedurę. Trzeba wydzielić etapy decyzji i zachować ich kolejność, budżety, przerwania i pojedynczą ścieżkę przekazania rozkazu.
- `APX_WeaponArea.uc(301)` · `CanSquadSeeLocation`, drugi argument, `Type mismatch in Out variable`. W SDK WOTC `X2TacticalVisibilityHelpers.uc` przyjmuje `const out TTile TestLocation`. Wyrażenie zwracające pole z `XComWorldData.GetTileCoordinatesFromPosition` należy zapisać do zmiennej typu `TTile`. Zachować warunek zasięgu wzroku oddziału i sprawdzać końcową pozycję obszaru.

Próby gry nie było. Bez nowego wyniku z Windows nie można podać wielkości skompilowanej funkcji ani stwierdzić powodzenia kolejnego budowania. Zakres zmian ograniczony do usunięcia przyczyn błędów i sprawdzenia regresji. Zasady taktyki i rewizja danych pozostają bez zmian.
