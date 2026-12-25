# StandardShot w porównaniu celów · #508

## Zakres

Punktem wejścia jest bieżąca lista akcji i celów gracza w
`APX_CombatPlanner.ChooseAction`. Dla jednego StandardShot można raz
sprawdzić strzelca, wyposażenie, trudność i licznik pudeł. Każdy legalny
cel ma własną tabelę oraz podgląd odczytane przez `ScoreAttack`.
Porównanie korzysta z tych samych danych także przy wyłączonym nagrywaniu.
Prognozowanie ruchu, koszt rezygnacji ze strzału oraz osobny plan dwóch
strzelców zachowują swoje reguły.

W SDK WOTC `X2AbilityArmorHitRolls.RollArmorMitigation` sumuje statystykę
oraz aktywne efekty dodatkowego pancerza bez losowania. Jednostka odejmuje
utracony pancerz w `XComGameState_Unit.GetArmorMitigation`. W prostym
przypadku bez dodatkowych efektów można użyć wartości
`GetArmorMitigationForUnitFlag` i uwzględnić przebicie raz.
Mnożnik draśnięcia pochodzi z `X2Effect_ApplyWeaponDamage`.
[Opis progów i rozkładów](experiment-506-shot-outcomes.pl.md).

## Próba Windows WOTC

Na zapisie Gas Station z odsłoniętym żołnierzem XCOM i dwoma widocznymi
przeciwnikami porównać legalne cele tego samego karabinu. Zapisać stan HP,
unik, pancerz, broń, dodatki i kolejność rozkazów. Powtórzyć z działem TLE1
z dodatkiem na pudło oraz z przeciwnikiem z tarczą. Sprawdzić, czy
obserwacje sprzed rozkazu dotyczą właściwego strzelca i celu. Porównać
decyzję z nagrywaniem i bez niego na tym samym stanie. Wynik pojedynczego
rzutu nie rozstrzyga o poprawności wyceny prawdopodobieństwa.

Scenariusz v142 wchodzi do [próby zbiorczej](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8074535794)
po zakończeniu wszystkich zadań.

## Reguły wyceny

W razie braku potwierdzenia strzał nadal przechodzi dotychczasową wycenę.
Przykłady to niespójny odczyt stanu, zmieniona zdolność, dodatkowe
obrażenia, aktywna regeneracja, tarcza, konieczność uwzględnienia priorytetu
cywilów lub nieznany dodatek. Dla aktywnego dodatku na pudło sam podgląd
trafienia jest niewystarczający.

Przy potwierdzonych danych wynik z #506 zastępuje dwa składniki
`ScoreDamage`. Każdy punkt oczekiwanej straty HP jest wart 8 punktów.
Eliminacja ma wagę 65 razy ograniczony współczynnik zagrożenia. Podstawa
oraz premia za trafienie i stan ran zachowują swoje wagi. Do tej premii
wchodzi celność po wspomaganiu. Próg dopuszczenia ataku wciąż sprawdza
natywną celność. Wartość uwolnienia sojusznika, porównanie ze Stasis
i zapis strzału z miejsca dostają tę samą szansę eliminacji. Dla
potwierdzonego strzału nie nalicza się dodatkowo korekty za regenerację.

Przykład kontrolny D12 zakłada 3 HP, zakres 3–5 i syntetyczną tabelę
66/0/32/2. Celność wynosi 98%, a szansa eliminacji 66%. Przy równym
zagrożeniu i braku wcześniejszych ran drugi cel z 3 HP i tabelą 80/0/0/20
wygrywa porównanie. Dla D14 z 2 HP i 4–6 tabela 19/0/9/72 daje 28%
szansy eliminacji bez obrażeń przy pudle. Dla działa z aktywnym dodatkiem
na pudło oczekujemy powodu `miss_damage` oraz wcześniejszej oceny. Żaden
z tych podziałów procentowych nie został odczytany z historycznego logu.

## Odczyt raportu

W v143 wpis `chosen` zawiera identyfikatory jednostki, zdolności i celu,
a także `shot_item` i `shot_history`. Dotychczasowe `target_score` oraz
`alt_score` zawierają oceny po korektach danego celu. Dla drugiego
widocznego, legalnego celu tej samej zdolności prefiks ma postać
`alt_shot_`. Zmiana broni, stanu historii, kolejności lub kompletności
celów unieważnia porównanie. Zapis dotyczy chwili przed wysłaniem akcji.
Pole `accepted` i późniejszy wynik gry nadal trzeba sprawdzać oddzielnie.

| Pole | Znaczenie |
| --- | --- |
| `shot_gate` | `priced` potwierdza pełny rachunek. Inna wartość wskazuje powód pominięcia. |
| `shot_raw`, `shot_hit` | Celność przed ograniczeniem oraz po uwzględnieniu wspomagania, w procentach. |
| `shot_table` | Pola tabeli SDK w kolejności sukces / krytyk / draśnięcie / pudło. Pierwsze może być ujemne. |
| `shot_part` | Obrażenia bazowe / rozrzut / szansa +1 / premia krytyczna / przebicie broni. |
| `shot_hp`, `shot_armor`, `shot_pierce`, `shot_mult` | Bieżące HP, pancerz przed przebiciem, osobne przebicie strzelca i mnożnik draśnięcia. |
| `shot_kill`, `shot_loss` | Prawdopodobieństwo eliminacji 0–1 oraz bezwarunkowa oczekiwana utrata HP. |

Analizator zwraca `shot_comparison` przy odpowiedniej decyzji
w `decision_evidence.decisions` i wypisuje obie prognozy w tekście.
Dla niepotwierdzonego wyniku nie uzupełnia wartości zerami. Raporty
sprzed v143 nie dostają tego pola. Rejestrator wykorzystuje istniejący
podgląd kandydata i wybranego rozkazu dopóki pasują jednostka, broń,
zdolność, stan historii i lista celów. Gdy nie ma odpowiedniego wpisu,
zachowuje poprzedni odczyt natywny.
