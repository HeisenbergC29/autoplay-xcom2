# Rozliczenie rozkazów Overwatch

[Zadanie #342](https://github.com/HeisenbergC29/autoplay-xcom2/issues/342)

Każda sesja ma w JSON sekcję `overwatch_orders`. Lista `orders` podaje numer
decyzji, żołnierza, turę, AP przed rozkazem, uzbrojenie i wyniki strzałów.
`by_unit` podsumowuje te dane dla poszczególnych żołnierzy.
Zbiorcze `overwatch_observations` i rozliczenie salw `patrol_overwatch`
pozostają dostępne osobno.

| Wynik rozkazu | Wymagane potwierdzenie |
| --- | --- |
| `fired` | Po udanym uzbrojeniu żołnierz oddał co najmniej jeden strzał z tej rezerwy. Pudło również zużywa reakcję. |
| `no_reaction` | Uzbrojenie się powiodło, a pełna historia do następnej tury gracza albo końca misji nie wykazała reakcji. |
| `unconfirmed` | Brakuje wiarygodnego powiązania albo obserwacja się urwała. Pole `reason` wskazuje przyczynę. |

Wyniki mogą pojawić się w raporcie po kolejnych decyzjach. Analizator
łączy je po żołnierzu, turze i kolejności w historii gry. Uwzględnia
znane warianty Overwatch z `tools/patrol_overwatch.py`. Pomija przerwane
próby, a reakcję przypisuje tylko przy `ow_reserve=spent`.
Przejęcie sterowania przez gracza lub luka w historii kończy obserwację.
Strzał potwierdzony przed przerwą zachowuje ważność. Sekcja `unmatched`
pokazuje uzbrojenia i strzały bez pasującego rozkazu. Pole `observed_phase`
podaje ostatni znany tryb sterowania przed zdarzeniem.

`review_no_reaction` wskazuje rozkazy bez reakcji do oceny taktycznej.
Analizator wyłącza z tej liczby do trzech tur oczekiwania na ten sam patrol
(`no_reaction_ambush`). Wymaga potwierdzenia zakończonej tury oczekiwania
oraz kompletnej listy z tym żołnierzem w czasie jego aktywnej rezerwy.
Powtórzenie licznika 3 nie przedłuża wyjątku.

`review_full_ap` zawęża tę ocenę do rozkazów wydanych przy co najmniej
dwóch AP. To próg dla zwykłej tury w podstawowych zasadach. Przy zmienionym
budżecie AP należy sprawdzić `ap_before`. Brak odczytu daje `null`.
Sam brak reakcji nie dowodzi, że żołnierz miał lepszą legalną akcję.

## Sprawdzenie analizatora

Uruchom `python tools/analyze-mission-log.py raport.zip --json wynik.json`.
Wskaż nową nazwę pliku wynikowego. Opcja `--launch-only` ogranicza analizę
do bieżącego `Launch.log`, bez kopii zapasowych.
Porównaj rozkazy dwóch żołnierzy w tej samej turze, gdy tylko jeden
oddał strzał. Sprawdź również zapis urwany przed kolejną turą i ponowne
włączenie autoplaya po oddaniu graczowi kontroli.

Testy syntetyczne można wykonać z katalogu repozytorium poleceniem
`python -m unittest discover -s tests -p test_overwatch_orders.py -v`.
