# #560 · Rozliczenie Blazing Pinions w historii obrażeń

## Odtworzenie na v164

W dziewięciu sesjach po v141 są łącznie 676 decyzji. W archiwalnym Trainyard (S7, v125) analizator poprawnie pokazuje straty z H2091 i osobny późniejszy atak, ale nie opisuje rozliczenia pola. H oznacza indeks historii gry, Q kolejność zapisu w sesji.

| Zapis | Stan gry | Obserwacja |
| --- | --- | --- |
| Q11918 | H1947 | Widoczny pierwszy etap BlazingPinionsStage1 |
| Q11923 | H1951 | Oczekujące pole od H1947, cztery środki |
| Q12565 | H2074 | Stan niepewny, identyczne środki |
| Q12663–12664 i Q12666–12667 | H2091 | 63543 traci 4 HP (14 → 10), 63559 traci 6 HP (10 → 4), tarcze pozostają na 0 |
| Q12668 | H2091 | Atak z zamaskowanym źródłem, niepełna lista celów |
| Q12712 | H2105 | Pole rozliczono w H2091, co wskazuje osobne result_history |
| Q12716 i Q12725–12726 | H2123 | StandardMelee odbiera 8 HP jednostce 63543 (10 → 2) |

## Podstawa powiązania

W WOTC SDK X2Ability_Archon.uc definiuje pierwszy etap od wiersza 191 i drugi od 456. Drugi etap stosuje efekt obrażeń dla wielu celów w wierszu 492. APX_PinionsKnowledge.uc w IsPinionsResult, MarkerPrecedesResult oraz ObserveFrame sprawdza poprzedni znacznik, wykonawcę, zdolność drugiego etapu, brak przerwania i pozycje zaobserwowanych środków. DescribeField zapisuje osobno moment rzucenia i moment rozliczenia. To pozwala wskazać mechanikę rozliczoną w tej samej historii. Pozostawiamy sprawcę obrażeń zamaskowanego. Z tych wpisów nie da się ustalić konkretnego środka dla każdej ofiary.

## Co dodaje analizator

Do istniejącego wpisu `resolved_target_losses` może dojść pole `pinions_resolution`. W Trainyard przy obu kluczach `2091:63543:0` i `2091:63559:0` zawiera te same dane.

| Pole | Wartość | Znaczenie |
| --- | --- | --- |
| cast_history, cast_seq | 1947, 11918 | Pierwszy etap zaobserwowany wraz z wynikiem gry |
| pending_seq | 11923 | Pierwsza obserwacja oczekującego pola |
| result_history, result_turn, result_seq | 2091, 17, 12668 | Historia rozliczenia oraz odpowiadający jej wynik z zamaskowanym sprawcą |
| reported_history, field_seq | 2105, 12712 | Stan gry i kolejny numer zapisu przy późniejszym potwierdzeniu rozliczenia |

Analizator wymaga jednej ciągłej kopii sesji od początku do potwierdzenia. Identyczny wpis z kopii zapasowej nie powiększa strat. Nie sklejamy dwóch urywków. Sprzeczne kopie lub uszkodzone wpisy przypisane do sesji wykluczają nowe powiązanie. Luka w historii jednej ofiary wyklucza tylko jej powiązanie, o ile nie ma innych konfliktów.

Oczekujące pole wymaga pełnej obserwacji środków (od jednego do ośmiu). W kolejnych odczytach może się zmienić widoczność. Porównujemy przypisanie pól mapy i współrzędnych do numerów środków. Przejściowy stan unknown może poprzedzać zgodne rozliczenie. Wygaśnięcie, przerwanie, cofnięcie historii, niezgodne pozycje i wiele wyników w jednej historii wykluczają dowód. Analizator korzysta z właściciela zapowiedzi wyłącznie do sprawdzenia ciągłości pola.

Każdy cel musi mieć zgodny zapis utraty zdrowia oraz pojedynczy wynik obrażeń umiejętności w tej samej historii i turze. Brak pełnej listy celów w wyniku zdolności nie przekreśla własnych pomiarów ofiary. Sprzeczny wynik szczegółowy wyklucza powiązanie dla tej osoby. Przy niepełnym pomiarze, kilku trafieniach w ten sam cel lub różnicy między wartością efektu i stratą HP pozostaje dotychczasowy opis. Nie dopisujemy identyfikatora sprawcy, nazwy jego ataku, typu obrażeń ani numeru środka.

## Weryfikacja

`tests/test_pinions_resolution.py` korzysta ze wspólnej próbki syntetycznej. Sprawdza metody, wejście ZIP z kopią zapasową, tekst i JSON. W porównaniu czterech archiwalnych logów z bazą `2b69c2d70799b55080fbde927b043f9f82e55ea6` jedyną zmianą JSON są dwa pola opisane powyżej. W tekście dochodzą dwie linie przy tych samych kluczach. Łączna utrata w H2091 pozostaje równa 10 HP, bez strat tarczy. H2123 pozostaje osobnym atakiem za 8 HP. Pozostałe osiem sesji bez zmian.

Kod gry i numer rejestratora v164 pozostają bez zmian. **Windows WOTC i gra · NOT RUN**. W [teście zbiorczym](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8074535794) warto zachować pełny log od początku misji, jeśli Archon zapowie pole, a po utracie widoczności nastąpi rozliczenie z obrażeniami kilku jednostek. Porównać obie historie, zdrowie i tarcze każdej osoby z zapisem gry. Brak takiego zdarzenia nie potwierdzi tej ścieżki.
