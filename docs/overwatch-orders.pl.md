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

### Strzał na przejściu między turami

Pierwszy wpis `decision` w następnej turze pokazuje ostatnią zatwierdzoną
klatkę przed wyborem akcji. Przykładowo, jeśli to klatka 22, żołnierz
może jeszcze rozliczyć rezerwę poprzedniej tury strzałem z klatki 19
lub 22. Strzał z klatki 23 pozostaje poza tym rozkazem. Liczy się
pierwsza decyzja całego oddziału, również gdy nie skończyła się rozkazem.
W JSON `orders[].shots[].turn` zachowuje faktyczną turę reakcji.
W tekście przy różnicy tur pojawia się np. `reaction turn=2 history=19`.

Zmiana fazy i wynik innego żołnierza nie wyznaczają takiej granicy.
Potwierdzenie braku strzału wymaga też odczytu historii do tej klatki.
Jeśli odczyt urwał się wcześniej, raport podaje `turn_not_drained`.
Starsze zapisy bez czasu pierwszej decyzji zachowują dotychczasową
granicę przy potwierdzonym odczycie kolejnej tury. Gdy możliwe zużycie
rezerwy w tej turze pozostaje nierozstrzygnięte, rozkaz ma status
`unconfirmed`, a strzał pozostaje w `unmatched`.

Te same granice obowiązują dla salwy patrolu. Tu dodatkowo trzeba
potwierdzić członkostwo strzelca w rezerwie i przynależność celu
do właściwego patrolu. [Porównanie 13 przebiegów i źródła w SDK](experiment-498-overwatch-boundary.pl.md)
opisuje także przypadki oddania sterowania i przerw w zapisie.

### Rozkazy do przeglądu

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
