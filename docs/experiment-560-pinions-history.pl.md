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
