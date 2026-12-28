# Sprawdź odwrót również przy skupieniu ognia

[Plan po v182](https://github.com/HeisenbergC29/autoplay-xcom2/issues/1#issuecomment-8166672393), [wynik](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8166662686). Zadanie [#608](https://github.com/HeisenbergC29/autoplay-xcom2/issues/608).

W Gas Station v182 aktywny cel ujawnionej grupy wystarczał do przerwania wszystkich 12 ocen odwrotu. Rozdzielić preferencję celu od przymusów, zachować pilny cel misji, ratunek i pozostałe blokady. Ujawnić powody jednoczesne.

## Próba zbiorcza

D15 i D18 przy aktywnym skupieniu mają ocenić pozycję lub wskazać konkretną dalszą przeszkodę. Porównać bezpieczną drogę, dach w zasięgu obu wrogów i pilne leczenie. Po każdej decyzji najwyżej jedno legalne zlecenie.

## Zakres zmian

Preferencja celu ujawnionej grupy nie blokuje już sprawdzenia odwrotu. APX_ConeRetreat.CapturePriorities zapisuje dziewięć flag w cone_retreat, osiem z nich zachowuje blokadę. Termin, ewakuacja i krwawienie pozostają osobnymi kontrolami APX_LastSoldier. Sprawdzono 512 kombinacji flag oraz przepływy wyboru i zlecenia na dachu, przy zejściu i pilnym ratunku.

Dokładne wyniki kontroli tej rewizji i ograniczenia są w powiązanym PR. Testy fragmentów UnrealScript korzystają z kontrolowanych odpowiedzi silnika. Kompilację Windows WOTC i rozgrywkę oceniamy na jednej końcowej wersji.
