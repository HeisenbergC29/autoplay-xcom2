# #564 · Police Station · zdrowie przy zakończeniu misji

W ChallengeTerrorPoliceStation v125 (S8, trudność 2) straty odnotowane dla XCOM wynoszą 37 HP. W H2174 MicroMissiles odbierają po 3 HP jednostkom 63691 i 63711. Zarejestrowano GremlinHeal w H2326 i H2329, po 3 HP. Raport zachowuje oba trafienia i sumę obserwowanych spadków niezależnie od późniejszej odnowy.

## Odtworzenie ostatniej historii

H oznacza numer stanu historii, Q kolejny numer zapisu sesji. Po Q8403 gra rozpoczyna zamykanie misji. Q8404 zawiera wynik Overwatch z H2479. W H2547 jest sześć zapisów unit_loss bez odpowiadających im wyników obrażeń. Q8426 otwiera końcowy odczyt stanu, a Q8442 potwierdza porażkę z rozliczoną historią do H2547.

| Jednostka | Q odczytów maksimum | Q spadku | HP w H2546 → H2547 | Maksimum wcześniej → na końcu | Brak do końcowego maksimum |
| --- | --- | --- | --- | --- | --- |
| 63685 | 8058 / 8427 | 8405 | 14 → 10 | 14 → 10 | 0 |
| 63691 | 8129 / 8429 | 8406 | 14 → 8 | 14 → 10 | 2 |
| 63697 | 8195 / 8431 | 8407 | 13 → 9 | 13 → 9 | 0 |
| 63703 | 8263 / 8433 | 8408 | 17 → 12 | 17 → 12 | 0 |
| 63711 | 8332 / 8436 | 8409 | 17 → 10 | 17 → 12 | 2 |
| 63719 | 7744 / 8439 | 8410 | 14 → 9 | 14 → 9 | 0 |

Bieżące HP spadają łącznie o 31. Suma maksimów spada o 27 pomiędzy próbkami. Dwóm osobom brakuje po 2 HP do końcowego maksimum. Zapis nie wskazuje przyczyny spadków ani dokładnego momentu, w którym zmieniło się maksimum.

## Źródła

- APX_MissionRecorder.uc, RecordCommittedLoss od 305, RecordUnit od 1218 oraz Observe od 2005. Bieżące HP z sąsiednich stanów gry mają własną historię. Odczyty maksimum w S8 mają tylko kolejność zapisu. Nie przypisujemy im numeru historii poprzedniego wiersza phase.
- WOTC SDK, XComGameState_Unit.uc, wiersze 6371–6372. GetCurrentStat i GetMaxStat są osobnymi odczytami. W X2TacticalGameRuleset.uc od 5023 rozpoczyna się EndTacticalGame. Samo wejście w ten stan nie rozstrzyga przyczyny zmiany HP.

## Jak czytać wynik

Analizator wymaga jednej ciągłej kopii sesji do end z wynikiem taktycznym, rozliczoną historią i odczytem finish. Gdy w logu jest natywne przejście do EndTacticalGame, musi dotyczyć tego samego obiektu reguł, który rozpoczął próbę. Odrębne kontrole ciągłości dla ataków, pól i efektów pozostają bez zmian. Przy konflikcie kopii, luce w zapisie lub niepełnej historii analizator pomija porównanie.

W `unattributed_damage.unexplained_hp_drops` do właściwych spadków dochodzi `terminal_comparison`. Wymagamy wcześniejszego pełnego zdrowia, niższego maksimum na końcu i spójności obu próbek ze zmierzoną parą HP. Dlatego nie dodajemy do różnicy wcześniejszej rany. Widoczna zmiana strony, niejednoznaczne pomiary lub osobny wynik dla tego celu w ostatniej historii wykluczają porównanie dla tej jednostki. Wpis pozostaje bez ustalonej przyczyny.

W `terminal_health` liczniki compared_units i recorded_loss_units mówią, dla ilu jednostek z końcowym zapisem straty udało się zebrać porównywalne pary. Sumy obejmują tylko te pary. Wartość observed_attack_hp_loss dotyczy osobno trafień rozpoznanych w observed_attack_damage w całej sesji. Gdy brakuje pomiarów, pozostaje nieznana.

## Sprawdzenie

W porównaniu czterech logów, 9 sesji i 676 decyzji z bazą `d5defca6e2e27db6b3852d6ed43237f50d0d6627` jedyne zmiany JSON to sześć porównań z tabeli i jedno podsumowanie w S8. W tekście doszło siedem wierszy. Straty, zgony, punktacja, rozliczenie Pinions w S7 oraz ustalenia Gas Station nie zmieniły się. Testy `tests/test_terminal_max_hp.py` wykorzystują dane syntetyczne, w tym odczyt ZIP przez CLI i rzeczywiste trafienie w ostatniej historii.

Bez zmian gry i rejestratora v164. **Windows WOTC i gra · NOT RUN** do [próby zbiorczej](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8074535794). Przy końcu misji Legacy zachować pełny log od początku. Porównać zdrowie i maksima przed ostatnią akcją i na końcu, wcześniejsze trafienia oraz leczenie. Jeżeli nie wystąpi podobny spadek, ta ścieżka pozostanie bez potwierdzenia w grze.
