# Widoczność sprawcy obrażeń

[Zadanie #350](https://github.com/HeisenbergC29/autoplay-xcom2/issues/350)

## Próba w WOTC

Porównaj trafienie, po którym drużyna traci ostatnią osobę widzącą sprawcę,
z trafieniem od przeciwnika niewidocznego przez cały czas. W obu przypadkach
sprawdź wpisy wyniku i obrażeń tego samego celu oraz utratę HP. Przy trafieniu
kończącym walkę zestaw obrażenia zapisane przez grę ze zdrowiem, które
rzeczywiście pozostało przed trafieniem.

## Odczyt od mission-report-v85

Sprawdź pole `source_evidence` w zdarzeniu `damage_result`.

| Wartość | Dowód |
| --- | --- |
| `visible_at_result` | Gracz widzi sprawcę w klatce wyniku. |
| `visible_before` | Gracz widział sprawcę w bezpośrednio poprzedzającej klatce. Dane obrażeń potwierdzają tę samą akcję. |
| `friendly` | Sprawca należy do gracza w chwili wyniku. |
| `masked` | Brak wystarczającego dowodu widoczności. Identyfikator pozostaje zerowy. |
| `missing` | Gra nie przekazała dodatniego identyfikatora sprawcy. |

Przy `visible_before` muszą zgadzać się kontekst rozstrzygniętej akcji,
sprawca, instancja i szablon zdolności oraz trafiony cel główny lub dodatkowy.
Wymagany jest dodatni zapis obrażeń HP lub absorpcji przez tarczę.
Rejestrator zachowuje wtedy identyfikator i nazwę akcji. Szczegóły przedmiotu,
efektu oraz niestandardowe typy obrażeń pozostają zamaskowane. Odrębny
wpis `result` lub `result_target` nadal opisuje widoczność po akcji.
Dlatego przy `visible_before` oczekiwane są w nim `source=0` i `unseen_attack`.
Planer nie korzysta z tego dowodu.

## Raport

W JSON sprawdź opcjonalną listę
`sessions[].unattributed_damage.observed_attack_damage` w istniejącej sekcji
diagnostyki obrażeń. Obejmuje ona potwierdzone dopasowania `direct_result=True`.
Każdy wpis ma unikalny `damage_key`. Pole `source_history` wskazuje klatkę
obserwacji. Raport dołącza `result_seq`, wynik rzutu i dostępną szansę,
gdy grupa `damage_group` dla tej samej klatki i celu daje jednoznaczny wynik.
Sprzeczne identyfikatory nie pozwalają przypisać trafienia. Starsze zapisy
bez tego dowodu nie odzyskują sprawcy z sąsiednich zdarzeń.

Porównaj `native_hp_damage` z `hp_loss`. Trafienie za 3 przy zmianie z 1 na 0 HP
oznacza utratę 1 HP. Wpisy akcji i obrażeń opisują jeden ubytek. Przy kilku
trafieniach w tej samej klatce nie przypisujemy całej zmiany HP każdemu
trafieniu. Znak `?` w tekście i `null` w JSON oznaczają brak pomiaru dla
pojedynczego trafienia. Nierozpoznane źródła pozostają w `resolved_target_losses`.

Test automatyczny uruchom z katalogu repozytorium poleceniem
`python -m unittest discover -s tests -p test_damage_visibility.py`.
