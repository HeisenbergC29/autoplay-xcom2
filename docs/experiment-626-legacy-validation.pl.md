# Sprawdź różne układy mapy i przygotuj wspólną próbę Legacy

[Plan po v182](https://github.com/HeisenbergC29/autoplay-xcom2/issues/1#issuecomment-8166672393), [wynik](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8166662686). Zadanie [#626](https://github.com/HeisenbergC29/autoplay-xcom2/issues/626).

Zbiorczy odbiór planu z dodatkowym wymaganiem użytkownika. Logika niezależna od misji, pól i identyfikatorów. Uwzględnić dopuszczalne kierunki patrolu z geometrii bieżącej strefy, bez przewidywania wyniku losowania. Weryfikacja całej paczki i starszych raportów.

## Próba zbiorcza

Pierwsza operacja Legacy, siedem misji, docelowo co najmniej 80 000 punktów. Gas Station, Trainyard, S5–S8 i zdolności z poprzedniego planu tylko w razie wystąpienia. Jedna wersja Windows po wszystkich poprawkach.

## Zakres zmian

Bieżąca strefa grupy i pozycja oddziału wyznaczają dopuszczalne kierunki. Porównujemy narożniki po odrzuceniu osiągniętych, możliwe przechwycenie, przekierowanie na cel i aktualny punkt na zegarze AI. Źródła to XComGameState_AIGroup.uc, XComAISpawnManager.uc i [analiza SDK](patrol-selection-algorithm.pl.md). Bez wywołania wyboru wroga, aktualizacji nawigacji czy losowania. Próbki ogranicza mobilność, zasięg reakcji, geometria i wspólna pula zapytań. Nie są gotową ścieżką. Kilku członków drużyny może osłaniać to samo pole. Dla rannego wcześniejszy limit 3 HP zastępuje relacja do stanu zdrowia i rozpoznanej siły ognia.

[Instrukcja v192](trial-v192.pl.md). W dwóch historycznych paczkach odczytano 9 sesji v125 i v141 z 676 decyzjami oraz jedną sesję v182 z 46 decyzjami. S5–S8 pokrywają Cemetery, Terror Bar, Trainyard i Police Station. To sprawdzenie danych, nie wynik rozgrywki nowej wersji. Ręczne ustawianie jednostek w starszych próbach może wpływać na stan startowy.

Dokładne wyniki kontroli tej rewizji i ograniczenia są w powiązanym PR. Testy fragmentów UnrealScript korzystają z kontrolowanych odpowiedzi silnika. Kompilację Windows WOTC i rozgrywkę oceniamy na jednej końcowej wersji.
