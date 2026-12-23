# Boczne dojście do wybuchowego obiektu

[#468](https://github.com/HeisenbergC29/autoplay-xcom2/issues/468) · 7B ·
`mission-report-v136` · baza v135 `6fc42f24987a7315f643aaf0d0929294abebf472`

W [teście wyboru trasy](../tests/test_scenery_approach_v136.py) żołnierz
porównuje pole X=5 (zysk 18) z X=−4 (zysk 9). Tylko pierwsze leży w zasięgu
wybuchu obiektu na (4,0). Przeciwnik na (11,0) ma mobilność 6 i dwa
założone standardowe AP. Stożek ma długość 3 pól, koszt 1 AP i może uszkodzić
otoczenie wyłącznie po chybieniu. Wszystkie pola są na tym samym poziomie.

| Dojście wroga | Koszt pola X=5 w v135 → v136 | Wybór X w v135 → v136 |
|---|---:|---:|
| Pierwsze pole (7,0) dostępne za koszt trasy 4 | 22 → 22 | −4 → −4 |
| (7,0) zablokowane, dostępne obejście | 0 → 22 | 5 → −4 |
| Z (7,0) brak widoku, dostępne obejście | 0 → 22 | 5 → −4 |
| Do (7,0) potrzeba 2 AP, dostępne obejście | 0 → 22 | 5 → −4 |
| Na żadnym dojściu nie zostaje AP na atak | 0 → 0 | 5 → 5 |

Obejście prowadzi przez (10,1), (9,1), (8,1), (7,1) do (6,1) lub lustrzanie
po drugiej stronie. Koszt trasy 5,414 daje ruch za 1 AP. Po nim zostaje 1 AP
na atak. Interpreter wykonuje kod UnrealScript, w tym odczyt krawędzi i kosztu
ruchu. Test podstawia połączenia, wynik natywnego wyszukiwania i widoczność.
Potwierdza możliwość ataku w tych warunkach. Nie przewiduje decyzji przeciwnika.

## Granice oceny

Po sprawdzeniu ataków z miejsca i nieskutecznej próbie z wyznaczonego pola
planista sprawdza do ośmiu sąsiadów. Pomija pole obiektu i wroga. Kończy
po pierwszym potwierdzeniu. Jedna decyzja nadal ma limit 12 odczytów trasy.
Jeżeli brakuje odczytu, wynik dla obiektu pozostaje nierozstrzygnięty.
Kolejne pola korzystają z wyniku tego samego obiektu w obrębie decyzji.

Przy ocenie jednego wroga i jednego obiektu każdą trasę sprawdzamy raz.
Zapamiętujemy jej koszt ruchu w AP albo brak potwierdzonej drogi. Dla każdej
zdolności osobno sprawdzamy zasięg, widoczność i koszt ataku. Przy 3 AP
i ruchu za 2 AP wróg nadal może użyć zdolności za 1 AP. Wynik trasy traci
ważność po zmianie historii gry.

W próbie z dwoma strzałami i ośmioma zablokowanymi polami wystarcza 8 odczytów
zamiast 12. Koszt pola X=5 spada z 42 do 0. W dwóch zestawach po cztery
stożki tylko najdłuższy sięga obiektu z (9,2). Po poprawce wszystkie 48
kolejności potwierdzają koszt 22, przed poprawką potwierdzało go 36.

## Próba Windows WOTC po integracji

W Blast from the Past na Dowódcy porównać pole obok widocznego pojazdu
z podobnym polem poza zasięgiem wybuchu, gdy proste dojście jest zablokowane.
Odnotować boczne dojście, widoczność, koszt ruchu, dostępne po nim ataki i wybór
pozycji. W razie chybienia sprawdzić w grze i raporcie osobno uszkodzenie
obiektu oraz ubytek HP żołnierza.
