# Psi Bomb od oznaczenia do skutku

[Zadanie #302](https://github.com/HeisenbergC29/autoplay-xcom2/issues/302) dotyczy raportu Trainyard. W jednej misji żołnierz może wejść pod kilka odrębnych oznaczeń. Sprawdzamy historię każdego efektu osobno.

## Próba Windows WOTC

1. W Trainyard włącz raport przed oznaczeniem Psi Bomb. Zapisz trzy obserwacje. Po pierwszym oznaczeniu żołnierz zmienia pole. Przy kolejnych obserwacjach ten sam żołnierz i inny żołnierz pozostają na polach. Jeśli sytuacja na to pozwala, odnotuj również wyjście i ponowne wejście w zasięg jednego efektu.
2. Dla każdego oznaczenia porównaj tożsamość efektu, natywny obrys widoczny przy oznaczeniu, zatwierdzone położenie bezpośrednio przed detonacją i natywny wynik. Gdy wykonawca znika z widoku, jego identyfikator nie może wrócić w zapisie skutku.
3. W osobnej próbie sprawdź dwa nachodzące na siebie obrysy. Brak wyniku lub przerwanie zapisu historii powinny pozostać jawne dla danego oznaczenia i żołnierza.

Kompilację i próbę wykonamy na wspólnej paczce.

## Dane raportu

`psi_bomb_mark` utrwala znane drużynie oznaczenie, identyfikatory `detonation_effect` i `detonation_stage2` oraz `detonation_preview_own`. Zachowuje dostępny wtedy obrys z natywnego podglądu, wraz z wysokością pól. Położenie żołnierza w tym obrysie jest obserwacją podglądu. Możliwa jest obserwacja pola bez dostępnego obrysu.

W SDK usunięcie efektu opóźnienia uruchamia zdarzenie, a `AbilityTriggerEventListener_ValidAbilityLocation` zbiera cele ponownie dla oznaczonego pola. Rejestrator szuka zakończonego etapu z tym samym wykonawcą, zdolnością i polem. Wymaga jednego pasującego efektu obecnego w sąsiedniej klatce albo dokładnego usunięcia tego efektu w tym samym natywnym łańcuchu. Zapisy ruchu powstają z zatwierdzonych, sąsiednich stanów własnego żołnierza. Zapis skutku zawiera położenie bezpośrednio przed detonacją. Nowe rekordy nie zawierają identyfikatora wykonawcy. Stare widoczne obserwacje bez dowodu klatki rozliczenia pozostają nierozstrzygnięte.

Pole `psi_bomb` w raporcie zestawia indywidualne oznaczenia, ruch i wynik na żołnierza. Potwierdzony wynik obrażeń wskazuje istniejący `damage_key`, gdy zgadzają się klatka, cel i dokładne zastosowanie drugiego etapu. Pozostałe wartości rozróżniają m.in. natywne pominięcie celu, pudło, odporność i nieustalony skutek. Brak rekordu obrażeń sam w sobie nie przesądza o wyniku. Nałożone obrysy, niezgodne identyfikatory, luka w historii i limit zapisu mają jawne oznaczenia. Rewizja nagrania to `mission-report-v70`, schemat APXREC nadal `v=1`.
